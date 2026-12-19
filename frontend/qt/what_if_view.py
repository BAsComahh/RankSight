"""Qt presentation and pointer gestures for the detached metric What-if scene."""
from dataclasses import dataclass
import math

import cv2
import numpy as np

from frontend.shared.layers import _Overlay, clear_targets
from .board import (SIDE_A_BGR, SIDE_B_BGR, badge_dict, draw_dashed_poly,
                    draw_pill_tag, place_badges)
from .live import HUD_MENU, LiveSelection, MOVE_ORDERS, _MoveIndex, _place_facing_arrow, distance_readout
from .profile_form import combat_stats


_CYAN = (248, 189, 56, 255)
_HALO = (28, 20, 12, 230)
_HIT = 8.


def _side(unit):
    return "B" if (unit.get("list_id") or unit.get("side")) == "B" else "A"


def _pixels(points):
    return np.rint(points).astype(np.int32)


def _handles(poly):
    center = poly.mean(axis=0)
    w, h = np.linalg.norm(poly[[1, 3]] - poly[0], axis=1)
    core = max(6., .35 * min(w, h))
    vectors = poly - center
    radius = np.linalg.norm(vectors, axis=1)[:, None]
    handles = center + vectors / radius * np.maximum(radius + 6., core + _HIT + 3.)
    return center, core, handles


def _clearance(poly):
    center, _, handles = _handles(poly)
    return center, float(np.linalg.norm(handles - center, axis=1).max() + _HIT + 6)


def _outline(canvas, poly, color, width=2, opacity=1.):
    points = [_pixels(poly)]
    cv2.polylines(canvas, points, True, (*_HALO[:3], round(230 * opacity)), width + 2, cv2.LINE_AA)
    cv2.polylines(canvas, points, True, color, width, cv2.LINE_AA)


class _Layers:
    def __init__(self):
        self.overlay_key = self.interactive_key = self.query_key = None
        self.badges = []


class WhatIfRenderer:
    """Layout and paint only. No access to the match or the Live camera."""

    def __init__(self):
        self.video_key = None
        self.operator = _Layers()
        self.audience = _Layers()
        self.polygons = {}

    @property
    def badges(self):
        return self.operator.badges

    def reset_audience(self):
        self.audience = _Layers()

    def mm_to_canvas(self, points):
        return np.asarray(points) * self.scale + self.origin

    def canvas_to_mm(self, points):
        return (np.asarray(points) - self.origin) / self.scale

    def layout(self, scene, size):
        key = scene.session_id, size
        if key != self.video_key:
            self.size = size
            dims = np.asarray(scene.board_size_mm)
            # Keep bottom-edge poses clickable above the floating console in every tool.
            margin_x, margin_top, margin_bottom = 14, 14, 58
            available = np.maximum(1, np.asarray(size) - (2 * margin_x, margin_top + margin_bottom))
            self.scale = min(available / dims)
            wh = np.maximum(1, _pixels(dims * self.scale))
            self.origin = (available - wh) // 2 + (margin_x, margin_top)
            x, y = self.origin
            w, h = wh
            # Use the same continuous transform as mm_to_canvas, before raster rounding.
            self.normalized_board_rect = tuple(map(float, np.r_[self.origin / size, dims * self.scale / size]))
            self.matrix = np.array([[self.scale, 0, x], [0, self.scale, y], [0, 0, 1]])
            self.background = np.full((*size[::-1], 3), (19, 14, 9), np.uint8)
            board = self.background[y:y+h, x:x+w]
            if scene.background is None:
                board[:] = (38, 32, 26)
                step = max(24, round(150 * self.scale))
                board[::step] = board[:, ::step] = (52, 44, 36)
            else:
                board[:] = cv2.warpPerspective(scene.background, np.diag([self.scale, self.scale, 1.])
                                               @ scene.background_to_plane, (int(w), int(h)))
            cv2.rectangle(board, (0, 0), (w-1, h-1), (96, 78, 62))
            self.video_key = key
        if self.operator.overlay_key is None or self.operator.overlay_key[:2] != (key, scene.scene_revision):
            self.polygons = {uid: self.mm_to_canvas(unit["corners_mm"]) for uid, unit in scene.units.items()
                             if not unit["removed"] and unit["corners_mm"] is not None}

    def overlay(self, scene, trays, labels, terrain, dragging, selected=None, *, focus=frozenset(), audience=False):
        layers = self.audience if audience else self.operator
        clear_ids = clear_targets(scene.result)
        key = self.video_key, scene.scene_revision, trays, labels, terrain, dragging, selected, focus, clear_ids
        if layers.overlay_key == key:
            return False, None
        layers.overlay_key = key
        w, h = self.size
        canvas = np.zeros((h, w, 4), np.uint8)
        occ = np.zeros((h, w), np.uint8)
        if terrain:
            for item in scene.terrain:
                poly = _pixels(self.mm_to_canvas(item["polygon_mm"]))
                color = (134, 118, 241) if item["kind"] == "blocking" else (137, 210, 109)
                cv2.fillPoly(canvas, [poly], (*color, 53))
                cv2.polylines(canvas, [poly], True, (*color, 205), 1, cv2.LINE_AA)
                cv2.polylines(occ, [poly], True, 1, 3)
        if trays:
            for ghost in scene.ghosts:
                start = self.mm_to_canvas(ghost["initial_corners_mm"])
                end = self.polygons[ghost["unit_id"]]
                draw_dashed_poly(canvas, start, (255, 243, 221, 205), halo=_HALO, thickness=1, dash=4, gap=3)
                a, b = (_pixels(p.mean(axis=0)) for p in (start, end))
                distance = np.linalg.norm(b - a)
                if distance > 1:
                    cv2.arrowedLine(canvas, tuple(a), tuple(b), _CYAN, 2, cv2.LINE_AA,
                                    tipLength=min(.25, 10 / distance))
                    cv2.line(occ, tuple(a), tuple(b), 1, 4)
        entries = []
        for uid, poly in self.polygons.items():
            if uid == dragging:
                continue
            color = (SIDE_A_BGR if _side(scene.units[uid]) == "A" else SIDE_B_BGR)[0]
            pts = _pixels(poly)
            if trays:
                opacity = .42 if focus and uid not in focus else 1.
                if uid not in clear_ids:
                    cv2.fillConvexPoly(canvas, pts, (*color, round(38 * opacity)))
                _outline(canvas, poly, (*color, round(255 * opacity)), opacity=opacity)
                if not audience and uid in scene.overlapping_unit_ids:
                    center, _, handles = _handles(poly)
                    ring = poly + 4 * (handles - center) / np.linalg.norm(handles - center, axis=1)[:, None]
                    draw_dashed_poly(canvas, ring, (69, 188, 255, 221), halo=_HALO, thickness=1, dash=4, gap=3)
            if labels:
                cv2.fillConvexPoly(occ, pts, 1)
                x, y, width, height = cv2.boundingRect(pts)
                entries.append((width * height, (x, y, x + width, y + height), uid, color, color, uid, False))
        layers.badges = []
        reserved = []
        if not audience and labels and selected in self.polygons and not dragging:
            center, radius = _clearance(self.polygons[selected])
            cv2.circle(occ, tuple(_pixels(center)), math.ceil(radius), 1, -1)
            reserved.append((*np.floor(center - radius), *np.ceil(center + radius)))
        for box, entry, dist in place_badges(entries, occ, w, h, 1., pre_placed=reserved):
            # In a crowded layout the occupancy solver can return a least-bad
            # overlap. Never cover a control with a label in that case.
            _, target, uid, color, *_ = entry
            if reserved and uid != selected and math.dist(center, np.clip(center, box[:2], box[2:])) < radius:
                continue
            opacity = .42 if focus and uid not in focus else 1.
            layers.badges.append(badge_dict(box, w, h, uid, color, color, unit_id=uid, unit_box=target,
                                          name=scene.units[uid].get("unit_name"), opacity=opacity))
        return True, canvas

    def interactive(self, scene, selection, *, audience=False, viewport=None):
        layers = self.audience if audience else self.operator
        scale = viewport[0] / self.size[0] if viewport and selection.tool == "distance" else 1.
        query_key = self.video_key, scene.query_revision, scale
        key = (query_key, selection.unit_id, selection.tool, selection.gesture_revision,
               None if audience else selection.hover_revision)
        if key == layers.interactive_key:
            return False, None
        layers.interactive_key = key
        if layers.query_key != query_key:
            painter = _Overlay(self.size[::-1], self.mm_to_canvas, screen_scale=scale)
            if scene.result:
                painter.result(scene.result)
            layers.query_key, layers.query_layer = query_key, painter.bgra
        if selection.dragging:
            canvas = np.zeros_like(layers.query_layer)
            poly = self.mm_to_canvas(selection.preview)
            cv2.fillConvexPoly(canvas, _pixels(poly), (*_CYAN[:3], 100))
            _outline(canvas, poly, _CYAN)
            draw_pill_tag(canvas, selection.readout, poly[:, 0].mean() + 10, poly[:, 1].min() - 34, 1.,
                          border_bgr=_CYAN[:3])
            return True, canvas
        canvas = layers.query_layer.copy()
        poly = self.polygons.get(selection.unit_id)
        if poly is not None:
            center, _, handles = _handles(poly)
            offset = (handles - center) / np.linalg.norm(handles - center, axis=1)[:, None]
            _outline(canvas, poly + offset * 3, _CYAN, 1)
            cv2.polylines(canvas, [_pixels(poly)], True, (255, 255, 255, 240), 1, cv2.LINE_AA)
            if audience or selection.tool != "select":
                return True, canvas
            for i, (p, handle) in enumerate(zip(_pixels(poly), _pixels(handles))):
                cv2.line(canvas, tuple(p), tuple(handle), (255, 242, 218, 190), 1, cv2.LINE_AA)
                cv2.circle(canvas, tuple(handle), 5, _HALO, -1, cv2.LINE_AA)
                cv2.circle(canvas, tuple(handle), 3, _CYAN, -1, cv2.LINE_AA)
                if i == selection.hover_handle:
                    cv2.circle(canvas, tuple(handle), 7, (255, 255, 255, 255), 2, cv2.LINE_AA)
        # UnitHud paints the shared amber destination, front and path above the range.
        return True, canvas


@dataclass
class _Press:
    scope: tuple
    point: np.ndarray
    kind: str
    uid: str | None
    query_epoch: int


class WhatIfSelection:
    """Transient interaction state. All committed poses belong to application.WhatIf."""

    def __init__(self, match):
        self.api = match.what_if
        self.renderer = WhatIfRenderer()
        self.scene = None
        self.unit_id = self.target_id = None
        self.tool, self.order = "select", "advance"
        self.anchor = self.card_anchor = (.5, .5)
        self.menu_left = False
        self.card_dragged = False
        self.gesture_revision = self.hover_revision = 0
        self._press = self.preview = self.hover_handle = self._move_index = None
        self.cursor = ""
        self.move_preview = {}
        self.readout = ""

    @property
    def dragging(self):
        return self._press.uid if self.preview is not None else None

    @property
    def scope(self):
        return self.scene.session_id, self.scene.scene_revision, self.renderer.size

    def _select_unit(self, uid):
        if uid != self.unit_id:
            self.card_dragged = False
            self.unit_id = uid

    def sync(self, scene, size):
        previous = self.scene
        old = self.scope if previous is not None else None
        self.renderer.layout(scene, size)
        self.scene = scene
        if old != self.scope:
            self.cancel()
            if self.unit_id not in self.renderer.polygons:
                self._select_unit(None)
                self._select_tool("select")
            elif self.card_dragged and not np.array_equal(
                    previous.units[self.unit_id]["corners_mm"], scene.units[self.unit_id]["corners_mm"]):
                # A viewport change reprojects the tray without moving it in the scene.
                self.card_dragged = False
            if self.target_id not in self.renderer.polygons:
                self.target_id = None
            self.reposition()
        if self._move_index is not None and self._move_index.result is not scene.result:
            self._move_index = None
            self.hover(None)

    def reposition(self, anchor=None, *, badges_ready=False):
        if not self.unit_id:
            return
        view = self.renderer
        poly = view.polygons[self.unit_id]
        center, radius = _clearance(poly)
        width, height = view.size
        # Reserve the full handle disk before placing the arc. Clamping the
        # arc itself against the far edge can put buttons across the unit.
        extent = HUD_MENU["menuWidth"] - HUD_MENU["arcCx"] + 12
        self.menu_left = center[0] + radius + extent > width and center[0] > width / 2
        if not badges_ready:
            self.anchor = ((center[0] + (-radius if self.menu_left else radius)) / width,
                           (center if anchor is None else anchor)[1] / height)
        if self.card_dragged:
            return
        boxes = {uid: (*(points.min(axis=0) / view.size), *(points.max(axis=0) / view.size))
                 for uid, points in view.polygons.items()}
        boxes[self.unit_id] = (*((center - radius) / view.size), *((center + radius) / view.size))
        badges = [(b["x"], b["y"], b["x"] + b["w"], b["y"] + b["h"], b["unitId"]) for b in view.badges]
        protected = [boxes[self.unit_id]]
        for ghost in self.scene.ghosts:
            if ghost["unit_id"] == self.unit_id:
                origin = view.mm_to_canvas(ghost["initial_corners_mm"])
                protected.append((*((origin.min(axis=0) - 6) / view.size),
                                  *((origin.max(axis=0) + 6) / view.size)))
        self.card_anchor = LiveSelection.place_card(view.size, view.size, boxes, badges, self.unit_id,
                                                    self.anchor, 186., protected=protected, arc_left=self.menu_left,
                                                    unit_center=center / view.size)

    def set_card_anchor(self, x, y):
        self.card_dragged = True
        self.card_anchor = (x, y)

    def hit(self, point):
        polygons = self.renderer.polygons
        if self.tool == "move":
            return "move", self.unit_id, None
        if self.tool == "select" and self.unit_id in polygons:
            center, core, handles = _handles(polygons[self.unit_id])
            if math.dist(point, center) <= core:
                return "translate", self.unit_id, None
            distances = np.linalg.norm(handles - point, axis=1)
            i = int(distances.argmin())
            if distances[i] <= _HIT:
                return "rotate", self.unit_id, i
        cursor = tuple(map(float, point))
        for uid in (self.unit_id, *reversed(polygons)):
            if uid in polygons and cv2.pointPolygonTest(polygons[uid].astype(np.float32), cursor, False) >= 0:
                return ("translate" if self.tool == "select" else "inspect"), uid, None
        return "", None, None

    def _lookup(self, point):
        scene, view = self.scene, self.renderer
        if (self.tool != "move" or scene.query_mode != self.order or not scene.result
                or scene.result.get("status") != "estimated" or not scene.result["spans"]):
            return {}
        cursor = view.canvas_to_mm(point)
        if (cursor < 0).any() or (cursor > scene.board_size_mm).any():
            return {}
        if self._move_index is None:
            self._move_index = _MoveIndex(scene.result)
        # Leave room to choose a heading inside a 20 mm hero's footprint.
        dead_zone = min(10., .15 * min(self._move_index.width, self._move_index.depth))
        preview = self._move_index.lookup(cursor, view.matrix, view.size, heading_dead_zone=dead_zone)
        if not preview.get("inside"):
            return {}
        return preview

    def hover(self, point):
        kind, handle, preview = "", None, {}
        if point is not None:
            kind, _, handle = self.hit(point)
            if kind == "move":
                preview = self._lookup(point)
                kind = "move" if preview else ""
        if (kind, handle, preview) == (self.cursor, self.hover_handle, self.move_preview):
            return False
        self.cursor, self.hover_handle, self.move_preview = kind, handle, preview
        self.hover_revision += 1
        return True

    def cancel(self):
        self._press = self.preview = None
        self.gesture_revision += 1
        self.hover(None)

    def press(self, point):
        self.hover(point)
        kind, uid, _ = self.hit(point)
        self._press = _Press(self.scope, point, kind, uid, self.scene.query_epoch)

    def motion(self, point, shift):
        press = self._press
        if not press:
            return self.hover(point)
        if press.kind not in ("rotate", "translate"):
            return self.hover(point)
        if press.kind == "translate" and self.preview is None and math.dist(point, press.point) <= 4:
            return False
        poly = np.asarray(self.scene.units[press.uid]["corners_mm"])
        center = poly.mean(axis=0)
        view = self.renderer
        if press.kind == "rotate":
            pivot = view.mm_to_canvas(center)
            delta = math.atan2(*(point - pivot)[::-1]) - math.atan2(*(press.point - pivot)[::-1])
            angle = (math.degrees(delta) + 180) % 360 - 180
            if shift:
                angle = round(angle / 15) * 15
            c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
            self.preview = center + (poly - center) @ [[c, s], [-s, c]]
            self.readout = f"{angle:+.0f}°"
        else:
            dest = np.clip(center + (point - press.point) / view.scale, 0, self.scene.board_size_mm)
            self.preview = poly + (dest - center)
            self.readout = f"{math.dist(dest, center)/25.4:.1f} in"
        self.gesture_revision += 1
        return True

    def release(self, point, shift):
        press = self._press
        now = self.api.snapshot()
        if (not press or not now.active or press.scope != (now.session_id, now.scene_revision, self.renderer.size)
                or press.query_epoch != now.query_epoch):
            self.cancel()
            return
        self.motion(point, shift)
        # motion() resolves the actual release point even if Qt coalesced
        # pointer moves. A 4 px click can cross two different headings.
        pose, witness = self.preview, self.move_preview
        self.cancel()
        if pose is not None:
            mm = self.renderer.canvas_to_mm(point)
            if (not np.all((0 <= point) & (point <= self.renderer.size))
                    or not np.all((0 <= mm) & (mm <= now.board_size_mm))):
                return
            self._select_unit(press.uid)
            return self.api.set_unit_pose(press.uid, pose)
        if math.dist(point, press.point) > 4:
            return
        if press.kind == "move":
            if not witness:
                return
            receipt = self.api.commit_move(press.uid, session_id=now.session_id, scene_revision=now.scene_revision,
                                           query_epoch=press.query_epoch, order=self.order, facing_edge=now.front_edge,
                                           span_index=witness["span_index"], corners_mm=witness["corners_mm"])
            if receipt.status != "rejected":
                self._select_tool("select")
            return receipt
        if press.uid:
            return self.inspect(press.uid, point)
        self.escape()

    def inspect(self, uid, point=None):
        if uid not in self.renderer.polygons:
            return
        if self.tool == "distance" and uid != self.unit_id:
            self.target_id = uid
            return self.api.query("distance", (self.unit_id, uid))
        if self.tool != "select":
            self.done()
        else:
            self.cancel()
        self._select_unit(uid)
        self.reposition(point)

    def _select_tool(self, tool):
        self.cancel()
        self.tool, self.target_id = tool, None
        self.order = "advance"

    def set_tool(self, tool):
        if self.unit_id and tool in ("select", "distance", "los", "move"):
            self._select_tool(tool)
            self.api.query(None)

    def done(self):
        self._select_tool("select")
        if self.scene.query_mode is not None:
            self.api.query(None)

    def clear(self):
        self.done()
        self._select_unit(None)

    def escape(self):
        if self._press:
            self.cancel()
        elif self.tool != "select":
            self.done()
        else:
            self.clear()

    def set_order(self, order):
        if self.tool == "move" and order in dict(MOVE_ORDERS) and order != self.order:
            self.cancel()
            self.order = order
            if self.scene.front_edge is not None:
                return self.api.query(order, [self.unit_id], facing_edge=self.scene.front_edge)

    def choose_facing(self):
        if self.tool == "move" and self.scene.front_edge is not None:
            self.cancel()
            return self.api.query(None)

    def _arrows(self):
        if self.tool != "los" and not (self.tool == "move" and self.scene.front_edge is None):
            return []
        poly = self.renderer.polygons[self.unit_id]
        viewport = np.asarray(self.renderer.size)
        margin = np.minimum(viewport / 2, np.maximum(viewport * .03, 21))
        arrows, placed = [], []
        for edge, midpoint in enumerate((poly + np.roll(poly, -1, axis=0)) / 2):
            normal = midpoint - poly.mean(axis=0)
            normal /= np.linalg.norm(normal)
            position = midpoint + normal * 47
            point = _place_facing_arrow(position, placed, margin, viewport)
            placed.append(point)
            x, y = point / viewport
            token = f"what_if:{self.scope}:{self.unit_id}:{self.scene.query_epoch}:{edge}"
            arrows.append(dict(edge=edge, token=token, x=float(x), y=float(y), selected=self.scene.front_edge == edge,
                               angleDeg=math.degrees(math.atan2(*normal[::-1]))))
        return arrows

    def set_facing(self, token):
        for arrow in self._arrows():
            if token == arrow["token"]:
                self.cancel()
                return self.api.query(self.order if self.tool == "move" else "los", [self.unit_id],
                                      facing_edge=arrow["edge"])

    def query_view(self):
        state = self.scene
        title = {"distance": "Distance", "los": "Line of sight", "move": "Movement preview"}.get(self.tool, "")
        reason = ("Calculating…" if state.busy else "Click a second unit." if self.tool == "distance"
                  else "Choose a facing arrow.")
        view = dict(title=title, epoch=state.query_epoch, status="waiting", metric="", reason=reason,
                    warnings=list(state.warnings), observed="—" if state.timestamp_seconds is None
                    else f"{state.timestamp_seconds:.2f}s", retained=False, showDistance=False, labelX=.5, labelY=.5)
        result = state.result
        if not result:
            return view
        view.update(status=result["status"], reason=state.error or result.get("reason", ""),
                    warnings=list(result.get("warnings", state.warnings)), retained=bool(result.get("retained_units")))
        if "distance_in" in result:
            points = self.renderer.mm_to_canvas([result["point_a_mm"], result["point_b_mm"]])
            view.update(showDistance=not self.dragging, **distance_readout(result, points, self.renderer.size))
        elif result.get("mode") == "los_many" and result["status"] == "ok":
            LiveSelection._summarize_los(view, result)
        elif result.get("mode") == "move" and result["status"] == "estimated":
            count = len(result["spans"])
            metric = f"{result['max_reach_mm']/25.4:.1f} in max · {count} spans"
            if self.order == "change_facing":
                metric = f"{count} sampled headings"
            elif self.order == "halt":
                metric = "Halt in place"
            view["metric"] = metric if count else "No clear landing"
        return view

    def data_key(self):
        return (self.scope, self.scene.query_revision, self.unit_id, self.target_id, self.tool, self.order,
                self.dragging, self.anchor, self.card_anchor, self.card_dragged, self.cursor, self.move_preview.get("label"))

    def data(self):
        unit = self.scene.units.get(self.unit_id, {})
        profile = unit.get("attributes", {})
        tags = [flag.title() for flag in ("engaged", "wavering") if unit.get("state", {}).get(flag)]
        stats = combat_stats(profile)
        for row in stats:
            row["objectName"] = "unitSpeed" if row["label"] == "Sp" else ""
        query = self.query_view()
        center = self.renderer.polygons[self.unit_id].mean(axis=0) / self.renderer.size if unit else (0., 0.)
        caption = "Drag to move · Rotate with a corner · Shift snaps to 15°"
        if self.tool == "distance":
            caption = f"Distance · {self.unit_id}" + (f" → {self.target_id}" if self.target_id else "")
        elif self.tool in ("move", "los"):
            caption = f"{self.tool.upper()} · {self.unit_id} · {query['metric'] or query['reason']}"
            if self.move_preview:
                caption = "Click to move here · " + self.move_preview["label"]
        return dict(selected=bool(unit), unitId=self.unit_id or "", targetId=self.target_id or "",
                    side=_side(unit), name=unit.get("unit_name", ""), classification=unit.get("classification") or "",
                    pointsText=f"{profile['points']} pts" if profile.get("points") is not None else "",
                    statusTags=tags, stats=stats, rulesSummary=", ".join(map(str, unit.get("special_rules") or ())),
                    tool=self.tool, order=self.order, facingArrows=self._arrows(),
                    anchorX=float(self.anchor[0]), anchorY=float(self.anchor[1]),
                    cardX=self.card_anchor[0], cardY=self.card_anchor[1], cardDragged=self.card_dragged,
                    centerX=float(center[0]), centerY=float(center[1]), hasPosition=bool(unit),
                    canQuery=bool(unit), queryBlock="", query=query, caption=caption,
                    canRefresh=False, refreshNote="",
                    handleRadius=_clearance(self.renderer.polygons[self.unit_id])[1] if unit and self.tool == "select" else 0.,
                    menuLeft=bool(self.menu_left), canChangeFacing=self.tool == "move" and self.scene.front_edge is not None,
                    dragging=bool(self.dragging), cursor=self.cursor)

    def controls(self):
        state = self.scene
        source = f"From Replay · Step {state.step_index}" if state.source_mode == "replay" else "From Live"
        if state.timestamp_seconds is not None:
            source += f" · {state.timestamp_seconds:.1f}s"
        rows = dict(A=[], B=[], removed=[])
        moved = {g["unit_id"] for g in state.ghosts}
        for uid, unit in state.units.items():
            group = "removed" if unit["removed"] else _side(unit)
            rows[group].append(dict(uid=uid, name=unit["unit_name"], moved=uid in moved,
                                    positioned=unit["corners_mm"] is not None))
        return dict(source=source, rows=rows, dirty=state.dirty, canUndo=state.can_undo)
