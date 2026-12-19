"""Coalesced observation queries with asynchronous results during live tracking."""

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
import json
import math
from numbers import Real
from threading import Event

from components.game_rules import ORDERS
from components.game_rules.scene import tray_provenance
from components.homography import transform_points
from components.registration.rule_state import edge_headings
from .config import MOVE_PARAMETERS
from .contracts import CommandReceipt, FrameRef, freeze


def _finite_real(value):
    if isinstance(value, bool) or not isinstance(value, Real) or not math.isfinite(value):
        raise ValueError
    return float(value)


def _pair(value):
    if not isinstance(value, (list, tuple)) or len(value) != 2:
        raise ValueError
    return value


def resolve_facing_edge(corners, facing, source_to_plane):
    angle = facing.get("angle_deg")
    if source_to_plane is not None and facing.get("source_ray") is not None:
        start, end = transform_points(facing["source_ray"], source_to_plane)
        dx, dy = end - start
        angle = math.degrees(math.atan2(dy, dx))
    if angle is None:
        raise ValueError("Choose a facing with a usable direction.")
    headings = edge_headings(corners)
    return min(range(4), key=lambda i: abs((headings[i] - angle + 180) % 360 - 180))


def run_rule_query(scene, mode, unit_ids, *, front_edge=None, cancel=None, move_parameters=()):
    from components.game_rules import line_of_sight, line_of_sight_many, measure_distance, reachable_poses

    if cancel is not None and cancel.is_set():
        return None

    if mode == "distance":
        return measure_distance(scene, *unit_ids[:2])
    if mode == "los":
        if len(unit_ids) == 1:
            return line_of_sight_many(scene, unit_ids[0], front_edge=front_edge, cancel=cancel)
        return line_of_sight(scene, *unit_ids[:2])
    return reachable_poses(scene, unit_ids[0], order=mode, front_edge=front_edge, cancel=cancel,
                           compact=True, **dict(move_parameters))


def frozen_rule_query(*args, **kwargs):
    return freeze(run_rule_query(*args, **kwargs))


def unavailable_result(scene, mode, ids, reason):
    warnings = list(dict.fromkeys(scene.get("warnings", ())))
    units = scene.get("units", ())
    if mode == "distance":
        units = [unit for unit in units if unit["unit_id"] in ids]
    provenance = tray_provenance(units, warnings)
    return freeze({"status": "unavailable", "reason": str(reason),
                   "tray_provenance": provenance, "warnings": warnings})


def _scene_key(scene):
    """Canonical rule inputs, independent of frame provenance and display fields."""
    unit_fields = ("unit_id", "corners_mm", "front_edge", "height", "side", "speed_in",
                   "unit_kind", "special_rules", "state", "tray_source", "needs_review")
    terrain_fields = ("terrain_id", "polygon_mm", "kind", "height")
    inputs = (scene["ruleset"], scene["board_size_mm"], scene.get("geometry_complete", True),
              scene.get("warnings", ()),
              [tuple(unit.get(field) for field in unit_fields) for unit in scene["units"]],
              [tuple(item.get(field) for field in terrain_fields) for item in scene["terrain"]])
    return json.dumps(inputs, sort_keys=True, separators=(",", ":"))


class GeometryQueries:
    def __init__(self, session, *, authorize=None):
        self._authorize = authorize
        self._session = session
        self._parameters = None
        self._pinned_move = None
        self.result = self._request = self._future = self._last_key = None
        self.result_request = None
        self._scope = self._cache = self._pending = None
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="game-rules")
        self._cancel_event = Event()
        self.epoch = 0

    @property
    def pinned_move(self):
        """Read-only Move observation. The detached rule scene stays private."""
        return self._pinned_move["observation"] if self._pinned_move is not None else None

    def invalidate(self):
        if self._pinned_move is not None:
            self._parameters = self._pinned_move = None
        self._cancel_event.set()
        self.epoch += 1
        self._last_key = self.result = None
        self.result_request = None
        self._cache = self._pending = None

    def result_current(self, view):
        request = self.result_request
        if (request is None or request["epoch"] != self.epoch or
                request["generation"] != self._session.generation or
                request["metadata"].get("calibration_version") != view.board.calibration_version):
            return False
        if request.get("pinned"):
            return True
        metadata = (view.current.prediction or {}).get("geometry_metadata", view.current.prediction_metadata)
        return (metadata is not None and request["view_revision"] == view.current.geometry_revision and
                request["metadata"]["frame_index"] == metadata["frame_index"])

    def _scene(self, view, metadata):
        return view.rules.scene(view.units, view.current.prediction, view.board.image_to_plane,
                                view.board.board_size_mm, metadata,
                                source_to_plane=view.board.source_to_plane, tracking=view.tracking,
                                allow_retained=not getattr(self._session, "offline", False),
                                calibration_version=view.board.calibration_version)

    @staticmethod
    def _observer_corners(scene, uid):
        for unit in scene["units"]:
            if unit["unit_id"] == uid:
                return unit["corners_mm"]
        raise ValueError(f"No accepted tray geometry is available for {uid}.")

    def _capture_move(self, view, scope, uid):
        metadata = (view.current.prediction or {}).get("geometry_metadata", view.current.prediction_metadata)
        if metadata is None or metadata.get("calibration_version") != scope[1]:
            raise ValueError("Move requires a current calibrated observation.")
        # Rule validation expects mutable JSON lists. Detach them once, without copying video or masks.
        scene = deepcopy(self._scene(view, metadata))
        observation = freeze(dict(scope=scope, unit_id=uid, metadata=metadata,
                                  view_revision=view.current.geometry_revision,
                                  image_to_plane=view.board.image_to_plane,
                                  source_to_plane=view.board.source_to_plane,
                                  observer_corners_mm=self._observer_corners(scene, uid)))
        return {"scene": scene, "observation": observation}

    def query(self, mode, unit_ids, reference, revision, *, facing=None):
        session, data = self._session, self._session.data
        if session.closed:
            return CommandReceipt("rejected", "Match is closed.")
        if mode is None:
            self.clear()
            return CommandReceipt("accepted")
        if self._authorize is not None:
            try:
                self._authorize()
            except ValueError as error:
                return CommandReceipt("rejected", str(error))
        if not isinstance(mode, str) or mode not in ("distance", "los", *ORDERS):
            return CommandReceipt("rejected", "Unknown geometry query or movement order.")
        if getattr(session, "offline", False) and mode != "distance":
            return CommandReceipt("rejected", "Offline results support Distance only.")
        if not isinstance(unit_ids, (list, tuple)) or not all(isinstance(uid, str) for uid in unit_ids):
            return CommandReceipt("rejected", "Select registered unit IDs.")
        if len(set(unit_ids)) != len(unit_ids):
            return CommandReceipt("rejected", "Select distinct units.")
        if mode in ORDERS and len(unit_ids) != 1:
            return CommandReceipt("rejected", "Move requires one unit.")
        if any(uid not in data.units.units for uid in unit_ids):
            return CommandReceipt("rejected", "A selected unit is no longer registered.")
        scope = session.generation, data.board.calibration_version
        pin = self.pinned_move
        reuse = mode in ORDERS and pin is not None and pin["scope"] == scope and pin["unit_id"] == unit_ids[0]
        if (not isinstance(reference, FrameRef)
                or type(reference.generation) is not int or reference.generation != session.generation
                or type(reference.calibration_version) is not int
                or reference.calibration_version != data.board.calibration_version
                or not isinstance(reference.source_size, tuple) or not all(type(n) is int for n in reference.source_size)
                or reference.source_size != tuple(data.board.source_size)):
            return CommandReceipt("rejected", "Query requires the current accepted observation.")
        metadata = data.current.prediction_metadata
        if not reuse and (metadata is None or type(revision) is not int or revision != data.current.view_revision
                          or reference.calibration_version != metadata.get("calibration_version", 0)
                          or type(reference.frame_index) is not int or reference.frame_index != metadata["frame_index"]
                          or isinstance(reference.timestamp_seconds, bool) or not isinstance(reference.timestamp_seconds, Real)
                          or reference.timestamp_seconds != metadata["timestamp_seconds"]):
            return CommandReceipt("rejected", "Query requires the current accepted observation.")
        los_many = mode == "los" and len(unit_ids) == 1
        if los_many or mode in ORDERS:
            try:
                angle = facing.get("angle_deg")
                ray = facing.get("source_ray")
                if angle is not None:
                    angle = _finite_real(angle)
                if ray is not None:
                    ray = tuple(tuple(_finite_real(v) for v in _pair(point)) for point in _pair(ray))
                    if ray[0] == ray[1]:
                        raise ValueError
                projection = pin["source_to_plane"] if reuse else data.board.source_to_plane
                if angle is None and (ray is None or projection is None):
                    raise ValueError
            except (AttributeError, TypeError, ValueError, OverflowError):
                return CommandReceipt("rejected", "Choose one of the four facing arrows.")
            facing = {"source_ray": ray, "angle_deg": angle}
        else:
            needed = 2 if mode in ("distance", "los") else 1
            if len(unit_ids) != needed:
                return CommandReceipt("rejected", f"{mode}: click {needed} unit{'s' if needed > 1 else ''}.")
            if facing is not None:
                return CommandReceipt("rejected", "This query does not take a temporary facing.")
        pinned = self._pinned_move if reuse else None
        self._scope = scope
        self.invalidate()
        if mode in ORDERS:
            try:
                self._pinned_move = pinned or self._capture_move(data, scope, unit_ids[0])
            except ValueError as error:
                self._parameters = None
                return CommandReceipt("rejected", str(error))
        self._parameters = mode, tuple(unit_ids), facing
        return CommandReceipt("pending", request_id=self.epoch)

    def tick(self):
        session = self._session
        view = session.data
        scope = session.generation, view.board.calibration_version
        changed = self._scope is not None and self._scope != scope
        if changed:
            self.invalidate()
        self._scope = scope
        move_parameters = (tuple(sorted(MOVE_PARAMETERS.items()))
                           if self._parameters and self._parameters[0] in ORDERS else ())
        # A bool compares equal to 0/1 but has different sampler validation rules.
        signature = tuple((name, type(value), value) for name, value in move_parameters)
        if self._last_key is not None and self._last_key[-1] != signature:
            self.invalidate()
            changed = True
        if self._future is not None and self._future.done():
            future, self._future = self._future, None
            request = self._request
            pending, self._pending = self._pending, None
            if request["epoch"] == self.epoch and request["generation"] == session.generation:
                # A later frame may already have replaced the displayed scene.
                scene_key, submitted_scene = pending
                try:
                    result = future.result()
                except Exception as error:
                    result = unavailable_result(submitted_scene, *scene_key[:2], error)
                else:
                    if result is not None:
                        self._cache = scene_key, result
                if result is not None:
                    self.result = result
                    self.result_request = freeze(request)
                    changed = True
        if self._parameters is None:
            return changed
        mode, ids, facing = self._parameters
        pin = self.pinned_move
        if pin is not None:
            metadata, revision = pin["metadata"], pin["view_revision"]
        else:
            prediction = view.current.prediction
            metadata = (prediction or {}).get("geometry_metadata", view.current.prediction_metadata)
            if prediction is None or metadata is None:
                if self.result is not None:
                    self.invalidate()
                    return True
                return changed
            revision = view.current.geometry_revision
        key = (self._parameters, revision, metadata["frame_index"], scope, self.epoch, signature)
        if self._future is not None or key == self._last_key:
            return changed
        self._last_key = key
        front_edge = None
        scene = {}
        try:
            if pin is not None:
                scene = self._pinned_move["scene"]
                front_edge = resolve_facing_edge(pin["observer_corners_mm"], facing, pin["source_to_plane"])
            else:
                scene = self._scene(view, metadata)
                if facing is not None:
                    corners = self._observer_corners(scene, ids[0])
                    front_edge = resolve_facing_edge(corners, facing, view.board.source_to_plane)
        except ValueError as error:
            self.result = unavailable_result(scene, mode, ids, error)
            self.result_request = None
            return True
        self._request = {"epoch": self.epoch, "generation": session.generation,
                         "view_revision": revision, "pinned": pin is not None,
                         "metadata": metadata if pin is not None else deepcopy(metadata),
                         "image_to_plane": pin["image_to_plane"] if pin is not None else view.board.image_to_plane.copy()}
        if getattr(session, "offline", False):
            available = {unit["unit_id"] for unit in scene["units"]}
            missing = [uid for uid in ids if uid in view.units.units and uid not in available]
            if missing:
                reason = f"Cannot measure distance in this frame. No valid tray for {', '.join(missing)}."
                self.result = unavailable_result(scene, mode, ids, reason)
            else:
                try:
                    self.result = freeze(run_rule_query(scene, mode, ids))
                except Exception as error:
                    self.result = unavailable_result(scene, mode, ids, error)
            self.result_request = freeze(self._request)
            return True
        scene_key = mode, ids, front_edge, _scene_key(scene), signature
        if self._cache is not None and self._cache[0] == scene_key:
            self.result = self._cache[1]
            self.result_request = freeze(self._request)
            return True
        self._cancel_event = Event()
        self._pending = scene_key, scene
        self._future = self._executor.submit(frozen_rule_query, scene, mode, ids, front_edge=front_edge,
                                            cancel=self._cancel_event, move_parameters=move_parameters)
        return True

    def clear(self):
        self._parameters = None
        self.invalidate()

    def close(self):
        self.clear()
        self._executor.shutdown(wait=False, cancel_futures=True)
