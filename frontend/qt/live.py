"""Live window selection and query presentation, derived from application snapshots."""
from types import MappingProxyType

import cv2
import numpy as np

from .profile_form import combat_stats

from application.geometry import resolve_facing_edge
from frontend.presentation import unit_removed
from components.game_rules import SpanBatch
from components.homography import transform_points
from components.registration.rule_state import edge_headings, effective_tray, inverse_projection


HUD_MENU = dict(menuWidth=416, menuHeight=266, arcCx=236, arcCy=133, arcRx=108, arcRy=124)


MOVE_ORDERS = (
    ("advance", "Advance"), ("double", "Double"), ("back", "Back"),
    ("sidestep_left", "Sidestep left"), ("sidestep_right", "Sidestep right"),
    ("change_facing", "Change facing"), ("halt", "Halt"),
)


def _tray(state, obj, unit_id):
    tray, _ = effective_tray(state.current.prediction, state.tracking, obj, unit_id,
                             state.board.calibration_version,
                             allow_retained=(state.stage == "playback" and state.mode == "live"
                                             and state.board.image_to_plane is not None),
                             image_to_plane=state.board.image_to_plane)
    return tray


def _place_facing_arrow(point, placed, margin, viewport):
    """Spread clamped controls when two tray edges point off the same board corner."""
    point = np.clip(point, margin, viewport - margin)
    if all(np.max(np.abs(point - other)) >= 39 for other in placed):
        return point
    xs, ys = [point[0]], [point[1]]
    for x, y in placed:
        xs.extend((x - 40, x + 40))
        ys.extend((y - 40, y + 40))
    candidates = (np.array((x, y)) for x in xs for y in ys
                  if margin[0] <= x <= viewport[0] - margin[0] and margin[1] <= y <= viewport[1] - margin[1])
    return min((candidate for candidate in candidates
                if all(np.max(np.abs(candidate - other)) >= 39 for other in placed)),
               key=lambda candidate: np.linalg.norm(candidate - point), default=point)


class _MoveIndex:
    """Vectorized nearest legal centre on each ray, built once per result."""

    def __init__(self, result):
        self.result = result
        corners = np.asarray(result["origin_corners_mm"])
        self.origin = np.asarray(result["origin_center_mm"])
        self.offsets = corners - self.origin
        self.depth = np.linalg.norm(corners[result["front_edge"]] - corners[(result["front_edge"] - 1) % 4])
        self.width = 2 * result["half_width_mm"]
        self.size = max(self.width, self.depth)
        spans = result["spans"]
        if isinstance(spans, SpanBatch):
            self.start, self.end = spans.start_mm, spans.end_mm
            self.direction, self.headings = spans.travel_dir, spans.heading_deg
            self.length = spans.e_mm - spans.s_mm
            self.base = spans.base_distance_mm + spans.s_mm
            previous = np.array([sum(bool(w[3]) for w in path) for path in spans.pre_prefixes], dtype=np.int32)
            self.pivots = previous[spans.pre_prefix_ids] + (spans.pivot_deg != 0)
        else:
            self.start = np.array([p["start_mm"] for p in spans])
            self.end = np.array([p["end_mm"] for p in spans])
            self.direction = np.array([p["travel_dir"] for p in spans])
            self.length = np.array([p["e_mm"] - p["s_mm"] for p in spans])
            self.base = np.array([p["base_distance_mm"] + p["s_mm"] for p in spans])
            self.pivots = np.array([sum(bool(w["pivot_deg"]) for w in p["path_prefix"]) for p in spans])
            self.headings = np.array([p["heading_deg"] for p in spans])
        theta = np.deg2rad(self.headings)
        self.forward = np.column_stack((np.cos(theta), np.sin(theta)))

    def lookup(self, cursor, inverse, size, *, heading_dead_zone=10.):
        result = self.result
        spans = result["spans"]
        if not len(spans):
            return {}
        if result["order"] == "change_facing":
            delta = cursor - self.origin
            radius = np.linalg.norm(delta)
            if radius > max(90, 1.5 * self.size):
                return {}
            heading = (result["origin_heading_deg"] if radius < heading_dead_zone
                       else np.degrees(np.arctan2(delta[1], delta[0])))
            i = np.argmin(np.abs((self.headings - heading + 180) % 360 - 180))
            center, distance = self.origin, 0.
            # The Live heading picker has a wider radius than the legal footprint.
            forward = self.forward[i]
            on_pose = bool(abs(delta @ forward) <= self.depth/2 + 1e-7 and
                           abs(delta[1]*forward[0] - delta[0]*forward[1]) <= self.width/2 + 1e-7)
        else:
            along = np.einsum("ij,ij->i", cursor - self.start, self.direction).clip(0, self.length)
            centers = self.start + self.direction * along[:, None]
            delta = cursor - centers
            longitudinal = np.einsum("ij,ij->i", delta, self.forward)
            lateral = delta[:, 1] * self.forward[:, 0] - delta[:, 0] * self.forward[:, 1]
            inside = (np.abs(longitudinal) <= self.depth/2 + 1e-7) & (np.abs(lateral) <= self.width/2 + 1e-7)
            squared = np.einsum("ij,ij->i", delta, delta)
            distances = self.base + along
            # lexsort is stable, so the span index breaks exact ties.
            i = np.lexsort((self.pivots, distances.round(9), squared.round(9), ~inside))[0]
            if not inside[i] and squared[i] > max(60, .75 * self.size)**2:
                return {}
            center = self.end[i] if along[i] == self.length[i] else centers[i]
            distance = distances[i]
            on_pose = bool(inside[i])

        angle = np.deg2rad(self.headings[i] - result["origin_heading_deg"])
        c, s = np.cos(angle), np.sin(angle)
        corners = center + self.offsets @ [[c, s], [-s, c]]
        edge = result["front_edge"]
        front = (corners[edge] + corners[(edge + 1) % 4]) / 2
        tip = front + self.forward[i] * 18
        prefix = spans.path_prefix(i) if isinstance(spans, SpanBatch) else spans[i]["path_prefix"]
        pivots = [j for j, p in enumerate(prefix) if p["pivot_deg"]]
        turns = ", ".join(f'{prefix[j]["pivot_deg"]:+g}°' for j in pivots)
        label = f"{distance/25.4:.1f} in"
        if result["order"] == "change_facing":
            label = "Turn " + (turns or "0°")
        elif result["order"] == "halt":
            label = "Halt"
        elif pivots:
            label += f" · {len(pivots)} pivot{'s' if len(pivots) > 1 else ''} ({turns})"
        points = [*corners, front, tip, *(w["center_mm"] for w in prefix), center]
        xy = (transform_points(points, inverse) / size).clip(0., 1.).tolist()
        return dict(corners=xy[:4], front=[xy[edge], xy[(edge+1) % 4]], direction=xy[4:6],
                    path=xy[6:], pivots=pivots, label=label, center=xy[-1],
                    corners_mm=corners.tolist(), span_index=int(i), distance_mm=float(distance),
                    inside=on_pose)


def distance_readout(result, points, size):
    """Keep the combined console value and the two tape label lines in sync."""
    inches = f"{result['distance_in']:.2f} in"
    mm = f"{result['distance_mm']:.1f} mm"
    center = points.mean(axis=0) / size
    dx, dy = points[1] - points[0]
    length = np.hypot(dx, dy)
    nx, ny = (dy / length, -dx / length) if length else (0., -1.)
    if ny > 0:
        nx, ny = -nx, -ny
    return dict(metric=f"{inches} · {mm}", inches=inches, millimetres=mm,
                labelX=float(center[0]), labelY=float(center[1]),
                labelNx=float(nx), labelNy=float(ny),
                contacts=(points / size).tolist())


class LiveSelection:
    def __init__(self, match):
        self.match = match
        self.unit_id = self.target_id = None
        self.tool, self.order = "select", "advance"
        self.facing = None
        self._picker_epoch = 0
        self._arrow_tokens = {}
        self._pressed_token = None
        self.anchor = (0.5, 0.5)
        self.card_anchor = (0.35, 0.5)
        self.note = self.refresh_note = ""
        self._move_index = None
        self._generation = None
        self._center_key = None
        self._center = None
        self.viewport_size = None
        self.badge_boxes = []

    def set_viewport_size(self, width, height):
        size = (float(width), float(height))
        if not (width > 0 and height > 0 and np.isfinite(width) and np.isfinite(height)) or size == self.viewport_size:
            return False
        self.viewport_size = size
        return True

    def set_badges(self, badges):
        """Cache active normalized unit/terrain label pills so card placement avoids covering them."""
        boxes = []
        for badge in badges or ():
            try:
                x = float(badge["x"])
                y = float(badge["y"])
                w = float(badge["w"])
                h = float(badge["h"])
            except (KeyError, TypeError, ValueError):
                continue
            if w > 0 and h > 0:
                boxes.append((
                    max(0.0, x - 0.004),
                    max(0.0, y - 0.004),
                    min(1.0, x + w + 0.004),
                    min(1.0, y + h + 0.004),
                    int(badge.get("objectId", -1)),
                ))
        self.badge_boxes = boxes

    def clear(self):
        self.unit_id = self.target_id = None
        self.tool, self.note, self.refresh_note = "select", "", ""
        self.card_anchor = (0.35, 0.5)
        self._clear_facing()
        self.match.geometry.clear()

    def _clear_facing(self):
        self._move_index = None
        self.facing = None
        self._picker_epoch += 1
        self._pressed_token = None
        self._arrow_tokens.clear()

    def set_card_anchor(self, x, y):
        self.card_anchor = (float(np.clip(x, 0.02, 0.98)), float(np.clip(y, 0.02, 0.98)))

    @staticmethod
    def _unit_boxes(state):
        prediction = state.current.prediction or {}
        height, width = state.current.frame.shape[:2]
        excluded = set(prediction.get("unavailable_ids", ())) | set(prediction.get("inactive_ids", ()))
        boxes = {}
        for obj, mask in zip(prediction.get("object_ids", ()), prediction.get("masks", ())):
            if obj in excluded:
                continue
            tray = _tray(state, obj, state.units.bindings.get(obj))
            if tray is not None:
                pts = np.asarray(tray["corners_image"], dtype=float)
                boxes[obj] = (pts[:, 0].min() / width, pts[:, 1].min() / height,
                              pts[:, 0].max() / width, pts[:, 1].max() / height)
            else:
                ys = np.flatnonzero(mask.any(axis=1))
                xs = np.flatnonzero(mask.any(axis=0))
                if len(xs):
                    boxes[obj] = (xs[0] / width, ys[0] / height, (xs[-1] + 1) / width, (ys[-1] + 1) / height)
        return boxes

    def _place_card(self, state, selected_obj, arc_anchor):
        """Place the floating left stat card near the unit while excluding the semicircle menu."""
        height, width = state.current.frame.shape[:2]
        # Prefer actual QML boardSurface dimensions so fixed-pixel card & menu footprints stay exact.
        vw, vh = (self.viewport_size if self.viewport_size is not None
                  else (min(float(width), 1080.0), min(float(height), 620.0)))
        card_px_h = 162.0
        uid = state.units.bindings.get(selected_obj)
        if uid is not None and uid in state.units.units:
            unit = state.units.units[uid]
            catalog = state.units.types.get(unit["type_id"], {})
            profile = {**catalog.get("attributes", {}), **unit.get("attributes", {})}
            if profile.get("engaged") or profile.get("wavering"):
                card_px_h = 186.0
        return self.place_card((width, height), (vw, vh), self._unit_boxes(state), self.badge_boxes,
                               selected_obj, arc_anchor, card_px_h)

    @staticmethod
    def place_card(size, viewport, boxes, badges, selected_obj, arc_anchor, card_px_h, *,
                   protected=(), arc_left=False, unit_center=None):
        """Score normalized HUD positions against units, labels and the menu arc."""
        width, height = size
        vw, vh = viewport
        scale = max(0.25, min(1.0, (vw - 24.0) / HUD_MENU["menuWidth"],
                              (vh - 24.0) / HUD_MENU["menuHeight"]))
        eff_w = max(1.0, vw / scale)
        eff_h = max(1.0, vh / scale)
        cw, ch = (274.0 if protected else 278.0) / eff_w, card_px_h / eff_h
        min_x, max_x = cw * 0.5 + 0.01, max(cw * 0.5 + 0.01, 1.0 - cw * 0.5 - 0.01)
        min_y, max_y = ch * 0.5 + 0.015, max(ch * 0.5 + 0.015, 1.0 - ch * 0.5 - 0.015)

        ux, uy = float(arc_anchor[0]), float(arc_anchor[1])
        menu_w = min(0.36, max(0.12, 166.0 / eff_w))
        menu_right_ext = min(0.38, max(0.14, (HUD_MENU["menuWidth"] - HUD_MENU["arcCx"]) / eff_w))
        menu_half_h = min(0.42, max(0.16, 126.0 / eff_h))
        menu_clamp_h = min(0.45, max(0.17, HUD_MENU["arcCy"] / eff_h))
        menu_cx = float(np.clip(ux, 0.01, max(0.01, 1.0 - menu_right_ext - 0.01)))
        menu_cy = float(np.clip(uy, menu_clamp_h + 0.01, max(menu_clamp_h + 0.01, 1.0 - menu_clamp_h - 0.01)))
        if protected:
            menu_cx = ux
        ax0 = max(0.0, menu_cx + 2.0 / eff_w)
        ay0 = max(0.0, menu_cy - menu_half_h)
        ax1 = min(1.0, menu_cx + menu_w)
        if arc_left:
            ax0, ax1 = max(0., menu_cx - menu_w), menu_cx
        ay1 = min(1.0, menu_cy + menu_half_h)
        arc_box = np.array([[ax0, ay0, ax1, ay1]], dtype=float)

        self_raw = boxes.get(selected_obj)
        self_boxes = (np.array([[max(0.0, self_raw[0] - 0.005), max(0.0, self_raw[1] - 0.005),
                                 min(1.0, self_raw[2] + 0.005), min(1.0, self_raw[3] + 0.005)]], dtype=float)
                      if self_raw is not None else np.empty((0, 4), dtype=float))
        others = [box for obj, box in boxes.items() if obj != selected_obj]
        other_boxes = np.asarray(others, dtype=float) if others else np.empty((0, 4), dtype=float)
        badge_boxes = np.asarray([box[:4] for box in badges], dtype=float)
        own_badges = [i for i, box in enumerate(badges) if box[4] == selected_obj]

        # Ultra-sparse candidate set: adjacent menu-hugging anchors + 4 local rings + 8x6 full-screen grid
        gap = 0.012
        cands = [
            (ax0 - cw * 0.5 - gap, uy),
            (ax0 - cw * 0.5 - gap, uy - ch * 0.45),
            (ax0 - cw * 0.5 - gap, uy + ch * 0.45),
            (ux - cw * 0.25, ay0 - ch * 0.5 - gap),
            (ux, ay0 - ch * 0.5 - gap),
            (ux - cw * 0.25, ay1 + ch * 0.5 + gap),
            (ux, ay1 + ch * 0.5 + gap),
            (ax1 + cw * 0.5 + gap, uy),
        ]
        if protected:
            ux, uy = unit_center
            left, top, right, bottom = protected[0]
            # Above or below the handles, align the menu-side edge with the unit.
            near_x = ux + (1 if arc_left else -1) * cw * .5
            for x in (near_x, ux):
                cands.extend(((x, top - ch * .5 - gap), (x, bottom + ch * .5 + gap)))
            cands.extend(((left - cw * .5 - gap, uy), (right + cw * .5 + gap, uy)))
        angles = np.linspace(0.0, 2.0 * np.pi, 16, endpoint=False)
        for radius in (0.14, 0.22, 0.30, 0.40):
            for ang in angles:
                cands.append((ux + radius * float(np.cos(ang)), uy + radius * 0.85 * float(np.sin(ang))))
        gx = np.linspace(min_x, max_x, 8)
        gy = np.linspace(min_y, max_y, 6)
        for py in gy:
            for px in gx:
                cands.append((float(px), float(py)))

        centers = np.asarray(cands, dtype=float)
        centers[:, 0] = np.clip(centers[:, 0], min_x, max_x)
        centers[:, 1] = np.clip(centers[:, 1], min_y, max_y)

        rect_x0 = centers[:, 0:1] - cw * 0.5
        rect_y0 = centers[:, 1:2] - ch * 0.5
        rect_x1 = centers[:, 0:1] + cw * 0.5
        rect_y1 = centers[:, 1:2] + ch * 0.5
        card_area = cw * ch

        def overlap_metrics(targets):
            if not len(targets):
                zeros = np.zeros(len(centers))
                return zeros, zeros, zeros
            ix = np.maximum(0.0, np.minimum(rect_x1, targets[:, 2][None, :]) - np.maximum(rect_x0, targets[:, 0][None, :]))
            iy = np.maximum(0.0, np.minimum(rect_y1, targets[:, 3][None, :]) - np.maximum(rect_y0, targets[:, 1][None, :]))
            inter = ix * iy
            ratio = inter.sum(axis=1) / max(1e-6, card_area)
            count = (inter > 1e-5).sum(axis=1).astype(float)
            return ratio, count, inter

        _, self_cnt, self_inter = overlap_metrics(self_boxes)
        if len(self_boxes):
            self_area = max(1e-4, float((self_boxes[0, 2] - self_boxes[0, 0]) * (self_boxes[0, 3] - self_boxes[0, 1])))
            self_occ = self_inter[:, 0] / self_area
        else:
            self_occ = np.zeros(len(centers))
        arc_ratio, arc_cnt, _ = overlap_metrics(arc_box)
        other_ratio, other_cnt, _ = overlap_metrics(other_boxes)
        _, badge_cnt, badge_inter = overlap_metrics(badge_boxes)
        if len(badge_boxes):
            badge_areas = np.maximum(1e-4, (badge_boxes[:, 2] - badge_boxes[:, 0]) * (badge_boxes[:, 3] - badge_boxes[:, 1]))
            badge_occ = (badge_inter / badge_areas[None, :]).sum(axis=1)
        else:
            badge_occ = np.zeros(len(centers))

        aspect = width / max(1.0, height)
        dx_edge = np.maximum(0.0, np.maximum(rect_x0[:, 0] - ux, ux - rect_x1[:, 0]))
        dy_edge = np.maximum(0.0, np.maximum(rect_y0[:, 0] - uy, uy - rect_y1[:, 0]))
        lead_dist = np.hypot(dx_edge * aspect, dy_edge)
        ctr_dist = np.hypot((centers[:, 0] - ux) * aspect, centers[:, 1] - uy)
        dist_cost = 6.0 * lead_dist + 8.0 * lead_dist ** 2 + 1.4 * ctr_dist
        if protected:
            # The arc can shift outward in QML. Prioritize the handles, then
            # short leaders on the side opposite the arc and a visible ghost.
            _, _, overlaps = overlap_metrics(np.asarray(protected))
            wrong_side = centers[:, 0] < ux if arc_left else centers[:, 0] > ux
            cost = (dist_cost * 4 + wrong_side * 1.5 + arc_ratio + other_ratio
                    + .2 * badge_occ + .6 * (overlaps[:, 1:] > 0).any(axis=1))
            if (overlaps[:, 0] == 0).any():
                cost[overlaps[:, 0] > 0] = np.inf
            else:
                cost += 100 * self_occ
        else:
            right_bias = np.where(centers[:, 0] > ux, 0.04, 0.0)
            menu_exclude = np.where(arc_cnt > 0, 1e6, 0.0) if (arc_cnt == 0).any() else 0.0

            cost = (menu_exclude
                    + 2.4 * self_occ + 0.35 * self_cnt
                    + 6.0 * arc_ratio + 1.8 * arc_cnt
                    + 4.5 * other_ratio + 0.06 * other_cnt
                    + 1.05 * badge_occ + 0.30 * badge_cnt
                    + dist_cost + right_bias)
            if own_badges:
                cost += 50 * (badge_inter[:, own_badges] > 0).any(axis=1)
        best = int(np.argmin(cost))
        return float(centers[best, 0]), float(centers[best, 1])

    def sync(self, state):
        if self._generation != state.source_ref.generation or state.stage != "playback":
            if self.unit_id is not None or self.tool != "select":
                self.clear()
            self._generation = state.source_ref.generation
        if self.unit_id is not None and (self.unit_id not in state.units.units or unit_removed(state, self.unit_id)):
            self.clear()
        offline = getattr(self.match, "offline", False)
        if self.target_id is not None and (self.target_id not in state.units.units or unit_removed(state, self.target_id)):
            self.target_id = None
            self.note = self.refresh_note = ""
            self.match.geometry.clear()
        if not offline and self._pinned_observation(state) is None:
            # Rule edits and recalibration retire the query. Wait for an explicit new selection.
            self.refresh_note = ""
            if self.tool in ("move", "los") and self.facing is not None:
                self._clear_facing()
            elif self.tool == "distance" and self.target_id is not None and not self.note:
                self.target_id = None
        if self.tool in ("los", "move"):
            unavailable = self.unavailable(state, self.unit_id)
            if unavailable and (self.facing is not None or self._arrow_tokens):
                self._clear_facing()
                self.match.geometry.clear()
            if self.facing is None:
                self.note = unavailable
        elif (offline and self.tool == "distance" and self.target_id is not None and self.note
              and not self.unavailable(state, self.unit_id) and not self.unavailable(state, self.target_id)):
            self.request(state)

    @staticmethod
    def object_id(state, unit_id):
        if unit_id is None:
            return None
        return next((obj for obj, uid in state.units.bindings.items() if uid == unit_id), None)

    @staticmethod
    def hit(state, x, y, hit_units=None):
        prediction, bindings = hit_units or (state.current.prediction or {}, state.units.bindings)
        height, width = state.current.frame.shape[:2]
        if not (0 <= x < width and 0 <= y < height):
            return None
        ix, iy = int(x), int(y)

        def on_tray(tray):
            return cv2.pointPolygonTest(np.asarray(tray["corners_image"], np.float32),
                                        (float(x), float(y)), False) >= 0

        def current_id(obj, unit_id):
            if (state.units.bindings.get(obj) == unit_id and unit_id in state.units.units
                    and not unit_removed(state, unit_id)):
                return unit_id
            return None

        # Retained rectangles are a fallback behind every current mask and tray.
        retained = []
        for obj, mask in reversed(list(zip(prediction.get("object_ids", ()), prediction.get("masks", ())))):
            unit_id = bindings.get(obj)
            if unit_id is None:
                continue
            tray = prediction.get("trays", {}).get(obj)
            on_mask = iy < mask.shape[0] and ix < mask.shape[1] and mask[iy, ix]
            if on_mask or (tray is not None and not tray.get("retained") and on_tray(tray)):
                return current_id(obj, unit_id)
            if (tray is None and hit_units is None) or (tray is not None and tray.get("retained")):
                retained.append((obj, unit_id, tray))
        for obj, unit_id, tray in retained:
            if tray is None:
                tray = _tray(state, obj, unit_id)
            if tray is not None and tray.get("retained") and on_tray(tray):
                return current_id(obj, unit_id)
        return None

    def _pinned_observation(self, state):
        if getattr(self.match, "offline", False) or self.tool not in ("move", "los", "distance"):
            return None
        pin = self.match.geometry.pinned_observation
        ids = (self.unit_id, self.target_id) if self.tool == "distance" else (self.unit_id,)
        if (pin is not None and pin["scope"] == (state.source_ref.generation, state.board.calibration_version)
                and pin["family"] == self.tool and pin["unit_ids"] == ids):
            return pin
        return None

    def _can_refresh(self, state):
        return state.stage == "playback" and state.mode == "live" and self._pinned_observation(state) is not None

    def unavailable(self, state, unit_id, *, ignore_pin=False):
        if unit_id not in state.units.units or unit_removed(state, unit_id):
            return "Select a registered unit."
        pin = None if ignore_pin else self._pinned_observation(state)
        if pin is not None and unit_id in pin["unit_ids"]:
            return ""
        obj = self.object_id(state, unit_id)
        if obj is None:
            return "Select a registered unit."
        prediction = state.current.prediction or {}
        tracking = state.tracking.get(unit_id)
        if tracking is not None and tracking.active and tracking.recovery_update_error:
            return "Recovery failed. Open Recover units to try again."
        if (obj in prediction.get("unavailable_ids", ()) or obj in prediction.get("inactive_ids", ()) or
                tracking is not None and (not tracking.active or tracking.status == "failed")):
            return "This unit has no accepted tracking position."
        try:
            inverse_projection(state.board.image_to_plane)
        except ValueError as error:
            return str(error)
        if _tray(state, obj, unit_id) is None:
            return "No accepted tray geometry is available for this unit."
        return ""

    def click(self, state, x, y, positive=True, *, hit_units=None):
        self.refresh_note = ""
        if state.stage != "playback":
            return
        if not positive:
            self.escape()
            return
        unit_id = self.hit(state, x, y, hit_units)
        if unit_id is None:
            self.clear()
            return
        if self.tool == "distance":
            if unit_id == self.target_id and self._pinned_observation(state) is not None:
                self.refresh(state)
                return
            self.target_id = unit_id if unit_id != self.unit_id else None
            self.request(state)
            return
        height, width = state.current.frame.shape[:2]
        self._select(unit_id, state, (x / width, y / height))

    def _select(self, unit_id, state, anchor):
        self.refresh_note = ""
        if self.tool in ("los", "move") and self.unit_id == unit_id:
            return
        if self.tool not in ("los", "move"):
            self.tool = "select"
        self.unit_id, self.target_id = unit_id, None
        self.anchor = anchor
        self.card_anchor = self._place_card(state, self.object_id(state, unit_id), self.anchor)
        self._clear_facing()
        self.request(state)

    def inspect(self, unit_id, state):
        if state.stage != "playback" or unit_id not in state.units.units or unit_removed(state, unit_id):
            return
        center = self.center(state, self.object_id(state, unit_id))
        self._select(unit_id, state, tuple(center) if center is not None else (0.5, 0.5))

    def set_tool(self, tool, state):
        self.refresh_note = ""
        if state.stage != "playback" or tool not in ("distance", "los", "move"):
            return
        if tool == "move":
            self.order = "advance"
        self.tool, self.target_id = tool, None
        self._clear_facing()
        self.request(state)

    def set_order(self, order, state):
        self.refresh_note = ""
        if self.tool == "move" and order in dict(MOVE_ORDERS) and order != self.order:
            self.order = order
            self.request(state)

    def refresh(self, state):
        return self.request(state, refresh=True)

    def request(self, state, *, refresh=False):
        if refresh and not self._can_refresh(state):
            return False
        self.refresh_note = ""
        distance = self.tool == "distance"
        ids = (self.unit_id, self.target_id) if distance else (self.unit_id,)
        reason = self.unavailable(state, self.unit_id, ignore_pin=refresh or distance)
        if not reason and distance and self.target_id is not None:
            reason = self.unavailable(state, self.target_id, ignore_pin=True)
        ready = self.target_id is not None if distance else self.tool in ("los", "move") and self.facing is not None
        reuse = not refresh and not distance and self._pinned_observation(state) is not None
        if ready and not reason:
            reference = state.source_ref if reuse else state.observation_ref
            mode = self.order if self.tool == "move" else self.tool
            receipt = self.match.geometry.query(mode, ids, reference, state.current.view_revision,
                                                facing=self.facing, refresh=refresh)
            if receipt.status != "rejected":
                self.note = ""
                return True
            reason = receipt.reason
        if refresh:
            self.refresh_note = reason
        else:
            self.match.geometry.clear()
            self.note = reason
            if self.facing is not None:
                self._clear_facing()
        return False

    def done(self):
        self.refresh_note = ""
        self.tool, self.target_id, self.note = "select", None, ""
        self._clear_facing()
        self.match.geometry.clear()

    def escape(self):
        self.done() if self.tool != "select" else self.clear()

    def hold_facing_token(self, token):
        if token in self._arrow_tokens:
            self._pressed_token = token

    def release_facing_token(self, token):
        if self._pressed_token == token:
            self._pressed_token = None

    def set_facing(self, token, state):
        self.refresh_note = ""
        self.release_facing_token(token)
        if state.stage != "playback" or self.tool not in ("los", "move") or self.unavailable(state, self.unit_id):
            return False
        entry = self._arrow_tokens.get(token)
        if entry is None or entry[0] != (state.source_ref.generation, self.unit_id, self._picker_epoch):
            return False
        self.facing = dict(entry[2])
        return self.request(state)

    def _facing_arrows(self, state, obj):
        pin = self._pinned_observation(state)
        try:
            if pin is not None:
                metric = np.asarray(pin["observer_corners_mm"], dtype=float)
                image = transform_points(metric, inverse_projection(pin["image_to_plane"]))
                matrix, source = pin["source_to_plane"], None
                revision = pin["view_revision"]
            else:
                tray = _tray(state, obj, self.unit_id)
                if tray is None:
                    return []
                image = np.asarray(tray["corners_image"], dtype=float)
                matrix, source = state.board.source_to_plane, tray.get("corners_source")
                metric = (transform_points(source, matrix) if source is not None and matrix is not None
                          else np.asarray(tray["corners_plane"], dtype=float))
                revision = state.current.geometry_revision
            inverse = inverse_projection(matrix) if matrix is not None else None
            selected = resolve_facing_edge(metric, self.facing, matrix) if self.facing is not None else None
        except ValueError:
            return []
        headings = edge_headings(metric)
        size = np.asarray(state.current.frame.shape[1::-1])
        viewport = np.asarray(self.viewport_size if self.viewport_size is not None else size)
        margin = np.minimum(viewport / 2, np.maximum(viewport * 0.03, 21))
        offset = max(28, 28 / min(viewport / size))
        center = image.mean(axis=0)
        metric_center = metric.mean(axis=0)
        generation = state.source_ref.generation
        key = (generation, self.unit_id, self._picker_epoch)
        revisions = sorted({revision, *(rev for scope, rev, _ in self._arrow_tokens.values() if scope == key)})[-3:]
        self._arrow_tokens = {token: entry for token, entry in self._arrow_tokens.items()
                              if entry[0] == key and (entry[1] in revisions or token == self._pressed_token)}
        arrows, placed = [], []
        for edge in range(4):
            next_edge = (edge + 1) % 4
            midpoint = (image[edge] + image[next_edge]) / 2
            tangent = image[next_edge] - image[edge]
            normal = np.array([tangent[1], -tangent[0]]) / np.linalg.norm(tangent)
            if normal @ (midpoint - center) < 0:
                normal = -normal
            position = _place_facing_arrow((midpoint + normal * offset) * viewport / size, placed, margin, viewport)
            placed.append(position)
            x, y = position / viewport
            token = f"{generation}:{self.unit_id}:{self._picker_epoch}:{revision}:{edge}"
            if token not in self._arrow_tokens:
                ray = None
                if inverse is not None:
                    front = (metric[edge] + metric[next_edge]) / 2
                    try:
                        ray = transform_points([metric_center, front], inverse)
                    except ValueError:
                        return []
                elif source is not None:
                    corners = np.asarray(source, dtype=float)
                    ray = [corners.mean(axis=0), (corners[edge] + corners[next_edge]) / 2]
                facing = MappingProxyType(dict(source_ray=tuple(map(tuple, ray)) if ray is not None else None,
                                               angle_deg=float(headings[edge])))
                self._arrow_tokens[token] = (key, revision, facing)
            arrows.append(dict(edge=edge, token=token, x=float(x), y=float(y), selected=edge == selected,
                               angleDeg=float(np.degrees(np.arctan2(normal[1], normal[0])))))
        return arrows

    def center(self, state, obj):
        key = (state.source_ref.generation, state.current.view_revision, state.mode, obj)
        if key != self._center_key:
            self._center_key, self._center = key, None
            prediction = state.current.prediction or {}
            if obj not in (*prediction.get("unavailable_ids", ()), *prediction.get("inactive_ids", ())):
                tray = _tray(state, obj, state.units.bindings.get(obj))
                if tray is not None:
                    self._center = np.asarray(tray["corners_image"]).mean(axis=0)
                else:
                    for object_id, mask in zip(prediction.get("object_ids", ()), prediction.get("masks", ())):
                        if object_id == obj:
                            yy, xx = np.nonzero(mask)
                            if len(xx):
                                self._center = np.array([(xx.min() + xx.max()) / 2, (yy.min() + yy.max()) / 2])
                            break
        if self._center is None:
            return None
        return (self._center / np.asarray(state.current.frame.shape[1::-1])).tolist()

    def move_preview(self, state, x, y):
        queries = self.match.geometry
        result = queries.result
        if (self.tool != "move" or self.facing is None or getattr(self.match, "offline", False)
                or state.stage != "playback" or state.mode != "live" or not queries.result_current(state)
                or not result or result.get("mode") != "move" or result["status"] != "estimated"
                or result["order"] != self.order or result["unit_id"] != self.unit_id or not result["spans"]):
            return {}
        size = np.asarray(state.current.frame.shape[1::-1])
        if not (0 <= x < size[0] and 0 <= y < size[1]):
            return {}
        try:
            matrix = queries.result_request["image_to_plane"]
            inverse = inverse_projection(matrix)
            cursor = transform_points([x, y], matrix)
            if self._move_index is None or self._move_index.result is not result:
                self._move_index = _MoveIndex(result)
            return self._move_index.lookup(cursor, inverse, size)
        except ValueError:
            return {}

    def query_view(self, state):
        title = {"distance": "Distance", "los": "Line of sight", "move": "Movement preview"}.get(self.tool, "")
        reason = self.note or "Waiting for the current observation…"
        if not self.note and self.tool == "distance" and self.target_id is None:
            reason = "Click a second unit."
        if not self.note and self.tool in ("los", "move") and self.facing is None:
            reason = ("Click one of the 4 direction arrows around the unit to choose its facing." if self.unit_id
                      else "Click a unit to choose its facing.")
        result = self.match.geometry.result
        request = self.match.geometry.result_request
        current = result is not None and (request is None or self.match.geometry.result_current(state))
        view = dict(title=title, epoch=self.match.geometry.epoch,
                    status="unavailable" if self.tool in ("los", "distance", "move") and self.note else "waiting",
                    metric="", reason=reason, warnings=[], observed="—", retained=False,
                    showDistance=False, labelX=0.5, labelY=0.5)
        pin = self._pinned_observation(state)
        if pin is not None:
            view["observed"] = f"{pin['metadata']['timestamp_seconds']:.2f}s"
        if not current:
            return view
        view.update(status=result.get("status", "unavailable"), reason=result.get("reason", ""),
                    warnings=list(result.get("warnings", ())))
        if "distance_in" in result:
            view["metric"] = f"{result['distance_in']:.2f} in · {result['distance_mm']:.1f} mm"
            view["retained"] = bool(result.get("retained_units"))
            if self.tool == "distance" and request is not None:
                try:
                    points = transform_points([result["point_a_mm"], result["point_b_mm"]],
                                              inverse_projection(request["image_to_plane"]))
                except ValueError:
                    view.update(status="unavailable", metric="", reason="Calibration projection is unusable.")
                else:
                    view.update(showDistance=True, **distance_readout(result, points, state.current.frame.shape[1::-1]))
        elif result.get("mode") == "move":
            view["retained"] = bool(result["retained_units"])
            if result["status"] == "estimated":
                count = len(result["spans"])
                metric = f'{result["max_reach_mm"]/25.4:.1f}" max · {count} spans'
                if not count:
                    metric = "No clear landing"
                elif self.order == "change_facing":
                    metric = f"{count} sampled headings"
                elif self.order == "halt":
                    metric = "Halt in place"
                if view["retained"]:
                    metric += " · occluded"
                if not result["geometry_complete"]:
                    metric += " · incomplete"
                view["metric"] = metric
        elif result.get("mode") == "los_many" and result["status"] == "ok":
            self._summarize_los(view, result)
        if request is not None:
            view["observed"] = f"{request['metadata']['timestamp_seconds']:.2f}s"
        return view

    @staticmethod
    def _summarize_los(view, result):
        targets = result["targets"]
        clear = sorted((row for row in targets if row["status"] == "clear"), key=lambda row: row["distance_in"])
        blocked = [row for row in targets if row["status"] == "blocked"]
        no_height = [row["unit_id"] for row in targets if row["status"] == "no_height"]
        uncertain = [row["unit_id"] for row in targets if row["status"] == "uncertain"]
        outside = [row["unit_id"] for row in targets if row["status"] == "out_of_arc"]
        ignored_units = [unit["unit_id"] for unit in result["ignored_no_height_units"]]
        ignored_terrain = result["ignored_no_height_terrain"]
        metrics = [f"{len(clear)} visible", f"{len(blocked)} blocked"]
        details = []
        if clear:
            details.append("Visible — " + ", ".join(f"{row['unit_id']} ({row['distance_in']:.2f} in)" for row in clear))
        if blocked:
            details.append("Blocked — " + ", ".join(f"{row['unit_id']} ({', '.join(row['blocked_by'])})" for row in blocked))
        if no_height:
            metrics.append(f"{len(no_height)} no Ht")
            details.append("Enemy Height unknown — " + ", ".join(no_height))
        if uncertain:
            metrics.append(f"{len(uncertain)} uncertain")
            details.append("Uncertain — " + ", ".join(uncertain))
        if outside:
            details.append("Outside the front arc — " + ", ".join(outside))
        if ignored_units or ignored_terrain:
            details.append("Ignored for missing Height — " + ", ".join([*ignored_units, *ignored_terrain]))
        if result["observer_retained"] or any(row["retained"] for row in targets):
            metrics.append("occluded")
        view.update(metric=" · ".join(metrics), reason="\n".join(details) or result["reason"])

    def data_key(self, state):
        """Source ticks alone do not change selection, observed geometry or query results."""
        query = self.match.geometry
        selection = None
        if self.unit_id is not None:
            obj = self.object_id(state, self.unit_id)
            unit = state.units.units.get(self.unit_id)
            pin = self._pinned_observation(state)
            observation = ((id(pin), pin["view_revision"]) if pin is not None else
                           (state.current.view_revision, state.current.geometry_revision, state.tracking.get(self.unit_id)))
            selection = (
                self.unit_id, obj, unit, state.units.types[unit["type_id"]] if unit else None,
                state.source_ref.generation, state.stage, state.mode, state.board.calibration_version,
                observation, state.current.frame.shape[:2], self.viewport_size, self._picker_epoch, self.facing,
            )
        return (selection, self.target_id, self.anchor, self.card_anchor, self.tool, self.order, self.note,
                self.refresh_note, query.epoch, id(query.result), id(query.result_request),
                query.result_request is not None and query.result_current(state))

    def data(self, state):
        obj = self.object_id(state, self.unit_id)
        unit = state.units.units.get(self.unit_id)
        catalog = state.units.types.get(unit["type_id"], {}) if unit else {}
        profile = {**catalog.get("attributes", {}), **unit["attributes"]} if unit else {}
        name = catalog.get("unit_name") or catalog.get("name") or ""
        classification = catalog.get("classification") or catalog.get("formation") or ""
        if classification == name:
            classification = ""
        points = profile.get("points")
        points_text = f"{points} pts" if points is not None else ""
        status_tags = [tag for tag, flag in (("Engaged", profile.get("engaged")), ("Wavering", profile.get("wavering"))) if flag]
        special_rules = profile.get("special_rules") or ()
        rules_summary = ", ".join(str(rule) for rule in special_rules if str(rule).strip())
        stats = combat_stats(profile)
        for row in stats:
            row["objectName"] = "unitSpeed" if row["label"] == "Sp" else ""
        center = self.center(state, obj) if obj is not None else None
        unavailable = self.unavailable(state, self.unit_id) if self.unit_id else "Select a unit on the board."
        side = catalog.get("list_id", "A") if unit else ""
        query = self.query_view(state)
        can_refresh = self._can_refresh(state)
        if self.tool == "distance":
            caption = (f"Distance · {self.unit_id} → {self.target_id}" if self.target_id
                       else f"Distance · {self.unit_id} · Click a second unit · Esc cancels")
            if query["retained"]:
                caption += " · occluded"
        elif self.tool in ("los", "move"):
            title = "LOS" if self.tool == "los" else "Move"
            heading = f"{title} · {self.unit_id}" if self.unit_id else title
            if query["status"] in ("ok", "estimated"):
                detail = query["metric"]
            elif query["status"] != "waiting" or self.facing is not None:
                detail = query["reason"]
            elif self.unit_id:
                detail = "Click a direction arrow · Esc cancels"
            else:
                detail = "Click a unit · Esc cancels"
            caption = f"{heading} · {' '.join(detail.splitlines())}"
        elif self.unit_id:
            caption = f"{self.unit_id} selected · D distance · L LOS · V move · Esc clears"
        else:
            caption = "Click a unit on the board · D distance · L LOS · V move"
        if can_refresh:
            caption = f"@{query['observed']} · {caption}"
        return dict(selected=unit is not None, unitId=self.unit_id or "", targetId=self.target_id or "",
                    side=side, name=name, classification=classification, pointsText=points_text,
                    statusTags=status_tags, stats=stats, rulesSummary=rules_summary,
                    tool=self.tool, order=self.order,
                    facingArrows=self._facing_arrows(state, obj) if self.tool in ("los", "move") and not unavailable else [],
                    anchorX=self.anchor[0], anchorY=self.anchor[1],
                    cardX=self.card_anchor[0], cardY=self.card_anchor[1],
                    centerX=center[0] if center else 0,
                    centerY=center[1] if center else 0, hasPosition=center is not None,
                    canQuery=unit is not None and not unavailable, queryBlock=unavailable,
                    query=query, caption=caption, canRefresh=can_refresh, refreshNote=self.refresh_note)
