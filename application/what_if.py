"""An isolated, owner-thread tactical scene with cancellable rule previews."""
from collections import deque
from collections.abc import Mapping
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from itertools import combinations
import math
from threading import Event
from types import MappingProxyType

import numpy as np

from components.game_rules import ORDERS, geometry as g, validate_scene
from components.homography import transform_points
from components.registration.rule_state import inverse_projection
from .config import MOVE_PARAMETERS
from .contracts import CommandReceipt, WhatIfSnapshot, command, freeze
from .geometry import frozen_rule_query, resolve_facing_edge, unavailable_result


def _thaw(value):
    """Rule validation deep-copies JSON records and cannot copy mapping proxies."""
    if isinstance(value, Mapping):
        return {key: _thaw(item) for key, item in value.items()}
    if isinstance(value, (tuple, list, frozenset, set)):
        return [_thaw(item) for item in value]
    if isinstance(value, np.ndarray):
        return _thaw(value.tolist())
    if isinstance(value, np.generic):
        return value.item()
    return value


def _unit(uid, row, catalog, *, live=False):
    type_id = row.get("type_id")
    record = catalog.get(type_id, {})
    # Historical attributes already include the defaults at the time of recording.
    attributes = row.get("attributes", {})
    if live:
        attributes = {**record.get("attributes", {}), **attributes}
    state = row.get("state")
    if row.get("active") is False or state in ("removed", "routed"):
        return None
    state = state if isinstance(state, Mapping) else {}
    if any(attributes.get(flag) or state.get(flag) for flag in ("removed", "routed")):
        return None
    size = record.get("dimension") or {}
    return dict(unit_id=uid, type_id=type_id, attributes=attributes, removed=False,
                unit_name=record.get("unit_name") or record.get("name") or type_id or uid,
                classification=record.get("classification"), list_id=record.get("list_id"),
                width_mm=size.get("width_mm"), depth_mm=size.get("depth_mm"),
                corners_mm=None, tray_source=row.get("tray_source"), needs_review=row.get("needs_review"),
                height=attributes.get("height"), speed_in=attributes.get("speed_in"),
                side=attributes.get("side"), unit_kind=attributes.get("unit_kind"),
                special_rules=attributes.get("special_rules", []),
                state={flag: state.get(flag, attributes.get(flag)) for flag in ("engaged", "wavering")})


def _live(session):
    data = session.data
    board, current, roster = data.board, data.current, data.units
    inverse_projection(board.image_to_plane)
    prediction = current.prediction or {"object_ids": []}
    geometry = prediction.get("geometry_metadata")
    matrix = board.image_to_plane
    for frame, metadata in ((current.geometry_frame, geometry),
                            (current.prediction_frame, current.prediction_metadata)):
        if (frame is not None and metadata is not None
                and metadata.get("calibration_version") == board.calibration_version):
            break
    else:
        frame, matrix = session.source.frame, board.source_to_plane
        if frame is None or matrix is None:
            raise ValueError("No video frame is paired with the current calibration.")
        inverse_projection(matrix)
        metadata = session.source.metadata()

    # A newer mask frame can still carry trays from an earlier calibration.
    # Leave Live intact and let RuleState check retained positions independently.
    if geometry is None or geometry.get("calibration_version") != board.calibration_version:
        prediction = {**prediction, "trays": {}}
        geometry = None
    scene = data.rules.scene(roster, prediction, board.image_to_plane, board.board_size_mm,
                             geometry or metadata, source_to_plane=board.source_to_plane,
                             tracking=data.tracking, allow_retained=True,
                             calibration_version=board.calibration_version)
    positioned = {unit["unit_id"]: unit for unit in scene["units"]}
    units = {}
    for uid, row in roster.units.items():
        unit = _unit(uid, row, roster.types, live=True)
        tracking = data.tracking.get(uid)
        if unit is not None and (tracking is None or tracking.active):
            units[uid] = {**unit, **positioned.get(uid, {})}
    return WhatIfSnapshot(source_mode="live", timestamp_seconds=metadata.get("timestamp_seconds"),
                          background=freeze(frame), background_to_plane=freeze(np.asarray(matrix, float)),
                          board_size_mm=board.board_size_mm, units=units, terrain=scene["terrain"])


def _terrain(item, board):
    if item.get("polygon_mm") is not None:
        return item
    for space in ("source", "image"):
        points, matrix = item.get("polygon_" + space), board.get(space + "_to_plane")
        if points is not None and matrix is not None:
            try:
                inverse_projection(matrix)
            except ValueError:
                continue
            return {**item, "polygon_mm": transform_points(points, matrix).tolist()}
    raise ValueError("Replay terrain has no usable projection.")


def _replay(session):
    replay = session.replay
    scene = replay.scene
    if not replay.active or scene is None:
        raise ValueError("Wait for a replay step to be displayed.")
    observation = scene["display_observation"]
    board = scene.get("calibration", {}).get("board", {})
    frame, matrix = scene.get("background"), board.get("image_to_plane")
    try:
        inverse_projection(matrix)
    except ValueError:
        frame = None
    terrain = [_terrain(item, board) for item in observation.get("rules", {}).get("terrain", ())]
    roster = (scene.get("metadata") or {}).get("units", {}).get("roster", {})
    records = roster.get("unit_types") or ()
    if not isinstance(records, Mapping):
        records = {row["type_id"]: row for row in records if isinstance(row, Mapping)}
    units = {}
    for uid, row in scene["units"].items():
        catalog = records if row.get("type_id") in records else session.data.units.types
        unit = _unit(uid, row, catalog)
        if unit is None:
            continue
        if row.get("position_status") == "available":
            # A bad historical tray must not suppress other units or become a blocker.
            try:
                tray = {"unit_id": uid, "corners_mm": _thaw(row.get("corners_mm"))}
                checked = validate_scene(dict(ruleset="kow4-mini", board_size_mm=_thaw(scene["board_size_mm"]),
                                              units=[tray]))
                unit["corners_mm"] = checked["units"][0]["corners_mm"]
            except (TypeError, ValueError, OverflowError):
                pass
        units[uid] = unit
    timestamp = observation.get("observation_timestamp_seconds")
    if timestamp is None:
        timestamp = observation.get("observation_source", {}).get("timestamp_seconds", observation.get("timestamp_seconds"))
    return WhatIfSnapshot(source_mode="replay", step_index=scene.get("step", {}).get("index", replay.selected),
                          timestamp_seconds=timestamp,
                          background=freeze(frame),
                          background_to_plane=None if frame is None else freeze(np.asarray(matrix, float)),
                          board_size_mm=scene["board_size_mm"], units=units, terrain=terrain)


def _scene(state):
    return _thaw(dict(ruleset="kow4-mini", board_size_mm=state.board_size_mm, terrain=state.terrain,
                      units=[unit for unit in state.units.values()
                             if not unit["removed"] and unit["corners_mm"] is not None],
                      warnings=state.warnings, geometry_complete=state.geometry_complete))


def _edge_angle(corners):
    dx, dy = g.sub(corners[1], corners[0])
    return math.atan2(dy, dx)


def _capture(session):
    state = _replay(session) if session.replay.active else _live(session)
    scene = validate_scene(_scene(state))
    units = _thaw(state.units)
    for unit in scene["units"]:
        corners = unit["corners_mm"]
        center = g.center(corners)
        unit.update(initial_center_mm=center, initial_offsets_mm=[g.sub(p, center) for p in corners],
                    edge0_angle=_edge_angle(corners))
        units[unit["unit_id"]] = unit
    state = replace(state, board_size_mm=tuple(scene["board_size_mm"]),
                    units=freeze(units), terrain=freeze(scene["terrain"]))
    blocking = [triangle for item in state.terrain if item["kind"] == "blocking"
                for triangle in g.triangles(item["polygon_mm"])]
    return state, blocking


def _overlap(a, b):
    # A stationary sweep uses the same open SAT intervals as movement.
    slabs = g.sweep_slabs(a, g.sat_axes(a), b, g.sat_axes(b), (0., 0.))
    return g.overlap_interval(slabs, (0., 0.)) is not None


def _derived(units, initial, blocking):
    warnings, ghosts, positioned = [], [], {}
    complete = True
    for uid, unit in units.items():
        if unit["removed"]:
            continue
        corners = unit["corners_mm"]
        if corners is None:
            complete = False
            warnings.append(f"{uid} has no accepted tray; the scene is incomplete.")
            continue
        positioned[uid] = corners
        if unit["tray_source"] == "retained":
            warnings.append(f"{uid}: using occluded (retained) tray position.")
        distance = math.dist(g.center(corners), unit["initial_center_mm"])
        angle = math.degrees(_edge_angle(corners) - unit["edge0_angle"]) % 360
        if abs(angle - 180) < 1e-10:
            angle = 180.
        elif angle > 180:
            angle -= 360
        if distance > .5 or abs(angle) > .5:
            ghosts.append(dict(unit_id=uid, initial_corners_mm=initial[uid]["corners_mm"],
                               current_corners_mm=corners, center_delta_mm=distance, rotation_delta_deg=angle))
    overlaps = {uid for uid, corners in positioned.items() if any(_overlap(corners, t) for t in blocking)}
    for a, b in combinations(positioned, 2):
        if _overlap(positioned[a], positioned[b]):
            overlaps.update((a, b))
    return dict(geometry_complete=complete, warnings=tuple(warnings), ghosts=freeze(ghosts),
                overlapping_unit_ids=frozenset(overlaps))


def _rotation(theta):
    c, s = math.cos(theta), math.sin(theta)
    return np.array(((c, s), (-s, c)))


def _max_delta(a, b):
    return np.linalg.norm(np.subtract(a, b), axis=1).max()


def _index(value):
    # NumPy classifies timedelta64 as an integer, but its dtype kind is 'm'.
    return type(value) is int or (isinstance(value, np.integer) and value.dtype.kind in "iu")


def _real(value):
    return _index(value) or isinstance(value, (float, np.floating))


def _coordinates(corners_mm):
    try:
        # Inspect the original scalars before NumPy can promote mixed bool/int rows.
        if len(corners_mm) != 4 or any(len(row) != 2 or not all(_real(v) for v in row) for row in corners_mm):
            raise ValueError
        points = np.asarray(corners_mm, dtype=float)
        if points.shape != (4, 2) or not np.isfinite(points).all():
            raise ValueError
        return points
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError("Expected four finite [x, y] corners in millimetres.") from error


def _rigid_pose(unit, points):
    offsets = np.asarray(unit["initial_offsets_mm"])
    # Least squares over SO(2) only. Correspondences are fixed, including for squares.
    with np.errstate(over="ignore", invalid="ignore"):
        center = points.mean(axis=0)
        covariance = offsets.T @ (points - center)
        theta = math.atan2(covariance[0, 1] - covariance[1, 0], np.trace(covariance))
        fitted = center + offsets @ _rotation(theta)
        if (not np.isfinite(fitted).all() or _max_delta(points, fitted) > .5
                or g.area((points - center).tolist()) * g.area(unit["initial_offsets_mm"]) <= 0):
            raise ValueError("The pose must preserve the original tray shape and vertex order.")
    return fitted


def _check_span(result, index, corners, submitted):
    spans = result["spans"]
    if not _index(index) or not 0 <= index < len(spans):
        raise ValueError("Unknown movement span.")
    # Halt and Change Facing have zero-length centre intervals. Heading still
    # matters, including for a 180-degree turn with the same footprint.
    start, end = spans.start_mm[index], spans.end_mm[index]
    center = corners.mean(axis=0)
    delta = end - start
    length2 = delta @ delta
    t = np.clip((center - start) @ delta / length2, 0., 1.) if length2 else 0.
    offsets = np.subtract(result["origin_corners_mm"], result["origin_center_mm"])
    theta = math.radians(spans.heading_deg[index] - result["origin_heading_deg"])
    witness = start + t * delta + offsets @ _rotation(theta)
    if max(_max_delta(corners, witness), _max_delta(submitted, witness)) > 1e-5:
        raise ValueError("Pose does not lie on the selected movement span.")


class WhatIf:
    """Publish each change once. Only detached scene data crosses into a worker."""

    def __init__(self, session):
        self._session = session
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="what-if-rules")
        self._pending = None
        self._state = WhatIfSnapshot()
        self._initial = self._blocking = None
        self._undo = deque(maxlen=200)

    @property
    def active(self):
        return self._state.active

    def snapshot(self):
        return self._state

    @command
    def open(self):
        session = self._session
        session.commands.require("what_if_open")
        try:
            captured, blocking = _capture(session)
            state = replace(captured, active=True, session_id=self._state.session_id + 1,
                            query_epoch=self._state.query_epoch + 1, query_revision=self._state.query_revision + 1,
                            **_derived(captured.units, captured.units, blocking))
        except (AttributeError, KeyError, TypeError, IndexError, OverflowError) as error:
            raise ValueError(f"Cannot capture this scene: {error}") from error

        # No changes to the previous tool until every projection and polygon succeeded.
        if session.replay.active:
            session.replay.clear()
        session.geometry.clear()
        self._initial, self._blocking = state.units, blocking
        self._state = state

    def _unit(self, uid, *, positioned=True):
        unit = self._state.units.get(uid) if isinstance(uid, str) else None
        if unit is None or unit["removed"]:
            raise ValueError("Choose an active sandbox unit.")
        if positioned and unit["corners_mm"] is None:
            raise ValueError(f"{uid} has no tray position.")
        return unit

    def _edit(self, units, *, committed=False):
        state = self._state
        derived = _derived(units, self._initial, self._blocking)
        state = replace(state, scene_revision=state.scene_revision + 1, units=units,
                        dirty=units != self._initial, can_undo=bool(self._undo), **derived)
        if committed or any(units[uid]["removed"] or units[uid]["corners_mm"] is None
                            for uid in state.query_unit_ids):
            self._query(state)
        else:
            self._query(state, state.query_mode, state.query_unit_ids, state.front_edge)

    def _change_unit(self, unit, *, corners=None, committed=False):
        uid = unit["unit_id"]
        if corners is None:
            updated = MappingProxyType(dict(unit, removed=True))
        elif _max_delta(corners, unit["corners_mm"]) <= 1e-3:
            if committed:
                self._query(self._state)
            return
        else:
            original = self._initial[uid]
            # Returning to the original pose should also clear dirty after roundoff.
            updated = (original if _max_delta(corners, original["corners_mm"]) <= 1e-8
                       else MappingProxyType(dict(unit, corners_mm=freeze(corners.tolist()))))
        self._undo.append(("unit", unit))
        self._edit(MappingProxyType({**self._state.units, uid: updated}), committed=committed)

    @command
    def set_unit_pose(self, unit_id, corners_mm):
        self._session.commands.require("what_if_edit")
        unit = self._unit(unit_id)
        self._change_unit(unit, corners=_rigid_pose(unit, _coordinates(corners_mm)))

    @command
    def remove_unit(self, unit_id):
        self._session.commands.require("what_if_edit")
        self._change_unit(self._unit(unit_id, positioned=False))

    @command
    def undo(self):
        self._session.commands.require("what_if_edit")
        if not self._undo:
            raise ValueError("No sandbox edits to undo.")
        kind, previous = self._undo.pop()
        if kind == "unit":
            previous = MappingProxyType({**self._state.units, previous["unit_id"]: previous})
        self._edit(previous)

    @command
    def reset_sandbox(self):
        self._session.commands.require("what_if_edit")
        if self._state.dirty:
            self._undo.append(("batch", self._state.units))
            self._edit(self._initial)

    @command
    def query(self, mode, unit_ids=(), *, facing_edge=None, angle_deg=None):
        self._session.commands.require("what_if_edit")
        if mode is None:
            self._query(self._state)
            return
        if not isinstance(mode, str) or mode not in ("distance", "los", *ORDERS):
            raise ValueError("Unknown sandbox query or movement order.")
        count = 2 if mode == "distance" else 1
        if (not isinstance(unit_ids, (list, tuple)) or len(unit_ids) != count
                or not all(isinstance(uid, str) for uid in unit_ids) or len(set(unit_ids)) != count):
            raise ValueError(f"Select {count} distinct unit ID(s).")
        units = [self._unit(uid) for uid in unit_ids]
        if mode == "distance":
            if facing_edge is not None or angle_deg is not None:
                raise ValueError("Distance does not take a facing.")
        elif angle_deg is not None:
            try:
                if facing_edge is not None or not _real(angle_deg) or not math.isfinite(angle_deg):
                    raise ValueError
            except (ValueError, OverflowError) as error:
                raise ValueError("Choose one finite angle or one facing edge.") from error
            facing_edge = resolve_facing_edge(units[0]["corners_mm"], {"angle_deg": float(angle_deg)},
                                              source_to_plane=None)
        elif not _index(facing_edge) or facing_edge not in range(4):
            raise ValueError("Choose one of the four facing arrows.")
        else:
            facing_edge = int(facing_edge)
        self._query(self._state, mode, tuple(unit_ids), facing_edge)
        return CommandReceipt("pending", request_id=self._state.query_epoch)

    def _cancel(self):
        if self._pending is not None:
            _, _, cancel, future, _ = self._pending
            cancel.set()
            future.cancel()
            self._pending = None

    def _query(self, state, mode=None, ids=(), edge=None):
        self._cancel()
        state = replace(state, query_epoch=state.query_epoch + 1, query_revision=state.query_revision + 1,
                        query_mode=mode, query_unit_ids=ids, front_edge=edge, result=None,
                        busy=mode is not None, error="")
        if mode is not None:
            cancel = Event()
            scene = _scene(state)
            parameters = tuple(MOVE_PARAMETERS.items()) if mode in ORDERS else ()
            future = self._executor.submit(frozen_rule_query, scene, mode, ids, front_edge=edge,
                                           cancel=cancel, move_parameters=parameters)
            self._pending = state.session_id, state.query_epoch, cancel, future, scene
        self._state = state

    def poll(self):
        if self._pending is None:
            return False
        session_id, epoch, cancel, future, scene = self._pending
        if not future.done():
            return False
        self._pending = None
        state = self._state
        if cancel.is_set() or session_id != state.session_id or epoch != state.query_epoch:
            return False
        error = ""
        try:
            result = future.result()
        except Exception as exc:
            error = str(exc) or type(exc).__name__
            result = unavailable_result(scene, state.query_mode, state.query_unit_ids, error)
        self._state = replace(state, busy=False, result=result, error=error, query_revision=state.query_revision + 1)
        return True

    @command
    def commit_move(self, unit_id, *, session_id, scene_revision, query_epoch, order, facing_edge,
                    span_index, corners_mm):
        self._session.commands.require("what_if_edit")
        unit = self._unit(unit_id)
        state = self._state
        result = state.result
        if (not all(_index(v) for v in (session_id, scene_revision, query_epoch, facing_edge))
                or (session_id, scene_revision, query_epoch) != (state.session_id, state.scene_revision, state.query_epoch)
                or not isinstance(order, str) or order not in ORDERS or order != state.query_mode
                or state.query_unit_ids != (unit_id,) or state.front_edge != facing_edge
                or state.busy or not result or result.get("status") != "estimated"
                or (result["unit_id"], result["order"], result["front_edge"]) != (unit_id, order, facing_edge)):
            raise ValueError("This movement preview is stale or does not match the selected unit and order.")
        submitted = _coordinates(corners_mm)
        corners = _rigid_pose(unit, submitted)
        _check_span(result, span_index, corners, submitted)
        self._change_unit(unit, corners=corners, committed=True)

    @command
    def clear(self):
        self._session.commands.require("what_if_close")
        self._discard()

    def _discard(self):
        """Internal handoff used by Replay and match lifecycle operations."""
        state = self._state
        if not state.active:
            return
        self._cancel()
        self._undo.clear()
        self._initial = self._blocking = None
        self._state = WhatIfSnapshot(session_id=state.session_id + 1, query_epoch=state.query_epoch + 1,
                                     query_revision=state.query_revision + 1)

    def close(self):
        self._discard()
        self._executor.shutdown(wait=False, cancel_futures=True)
