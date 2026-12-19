"""Cached overlays for accepted geometry queries."""

import cv2
import numpy as np

from components.game_rules import SpanBatch
from components.homography import transform_points
from components.registration.rule_state import inverse_projection


_HALO = (18, 26, 34)
_GREEN = (125, 230, 77)
_AMBER = (73, 191, 255)
_TRAY_COLORS = {
    "clear": _GREEN,
    "blocked": (89, 81, 248),
    "uncertain": _AMBER,
    "no_height": (165, 158, 151),
}


def _over(canvas, pixels, colors, opacity):
    """Composite straight alpha, as used by QImage.Format_ARGB32."""
    previous = canvas[pixels]
    if canvas.shape[2] == 3:
        canvas[pixels] = np.rint(colors * opacity + previous * (1 - opacity)).astype(np.uint8)
        return
    remaining = (previous[:, 3:] / 255.0) * (1 - opacity)
    alpha = opacity + remaining
    rgb = (colors * opacity + previous[:, :3] * remaining) / alpha
    canvas[pixels] = np.rint(np.column_stack((rgb, alpha * 255))).astype(np.uint8)


def focus_units(selected, target, result):
    """Only targets represented by the current query overlay share focus."""
    if not selected:
        return frozenset()
    ids = {selected}
    if target:
        ids.add(target)
    if result and result.get("mode") == "los_many" and result.get("status") == "ok":
        ids.update(t["unit_id"] for t in result["targets"] if t["status"] in _TRAY_COLORS)
        ids.update(t["unit_id"] for t in result["ignored_no_height_units"])
    return frozenset(ids)


def clear_targets(result):
    if not result or result.get("mode") != "los_many" or result.get("status") != "ok":
        return frozenset()
    return frozenset(t["unit_id"] for t in result["targets"] if t["status"] == "clear")


def _tape_marks(line_mm, project, screen_scale):
    """Project physical half-inch stations before rounding, including both contacts."""
    start, end = np.asarray(line_mm, dtype=float)
    length = np.linalg.norm(end - start)
    if length < 1e-8:
        return []
    offsets = np.r_[0., np.arange(12.7, length - 1e-8, 12.7), length]
    points = project(start + offsets[:, None] * ((end - start) / length))
    delta = points[-1] - points[0]
    pixels = np.linalg.norm(delta)
    if pixels < 1e-8:
        return []
    normal = np.array([-delta[1], delta[0]]) / (pixels * screen_scale)
    spacing = np.linalg.norm(np.diff(points, axis=0), axis=1) * screen_scale
    density = spacing * 25.4 / np.diff(offsets)
    marks = []
    last = points[0]
    for i, center in enumerate(points):
        cap = i in (0, len(points) - 1)
        if not cap:
            # Account for a partial last interval and local perspective.
            ppi = min(density[i-1], density[i]) + 1e-8
            # Steps count half-inch stations. Below 2 px/in use multiples of 5 in.
            step = (1 if ppi >= 8 else 2 if ppi >= 4 else 4 if ppi >= 2
                    else 10 * int(np.ceil(4 / (5 * ppi))))
            if i % step or np.linalg.norm(center - last) * screen_scale < 4 - 1e-8:
                continue
            if np.linalg.norm(points[-1] - center) * screen_scale < 4 - 1e-8:
                continue
        last = center
        arm = normal * (8 if cap else 3 if i % 2 else 5)
        marks.append((np.stack((center - arm, center + arm)), cap))
    return marks


class _Overlay:
    def __init__(self, shape, project, screen_scale=1.):
        self.bgra = np.zeros((*shape, 4), np.uint8)
        self.project_float = project
        self.screen_scale = screen_scale

    def project(self, points):
        return np.rint(self.project_float(points)).astype(np.int32)

    def tape(self, line_mm):
        marks = _tape_marks(line_mm, self.project_float, self.screen_scale)
        if not marks:
            self.dot(self.project(line_mm)[0], _HALO, 4)
            self.dot(self.project(line_mm)[0], (235, 248, 255), 2)
            return
        strokes = [(self.project(line_mm), 2)]
        strokes.extend((np.rint(points).astype(np.int32), 2 if cap else 1) for points, cap in marks)
        # Draw every halo first so cross strokes never cut the spine.
        for halo in (True, False):
            for points, width in strokes:
                thickness = max(1, round((width + 2 * halo) / self.screen_scale))
                self.line(points, _HALO if halo else (235, 248, 255), 235 if halo else 255, thickness)

    def _paint(self, points, pad, color, alpha, draw):
        x, y, width, height = cv2.boundingRect(points)
        x0, y0 = max(0, x - pad), max(0, y - pad)
        x1, y1 = min(self.bgra.shape[1], x + width + pad), min(self.bgra.shape[0], y + height + pad)
        if x0 >= x1 or y0 >= y1:
            return
        mask = np.zeros((y1 - y0, x1 - x0), np.uint8)
        draw(mask, points - np.array([x0, y0], np.int32))
        pixels = mask > 0
        _over(self.bgra[y0:y1, x0:x1], pixels, np.asarray(color), mask[pixels, None] * (alpha / 65025.0))

    def line(self, points, color, alpha=245, thickness=2):
        self._paint(points, thickness + 2, color, alpha,
                    lambda mask, pts: cv2.line(mask, tuple(pts[0]), tuple(pts[1]), 255, thickness, cv2.LINE_AA))

    def dot(self, point, color, radius, alpha=245):
        self._paint(point.reshape(1, 2), radius + 2, color, alpha,
                    lambda mask, pts: cv2.circle(mask, tuple(pts[0]), radius, 255, -1, cv2.LINE_AA))

    def polygon(self, points, color, alpha, thickness=None):
        if thickness is None:
            self._paint(points, 2, color, alpha,
                        lambda mask, pts: cv2.fillConvexPoly(mask, pts, 255, cv2.LINE_AA))
        else:
            self._paint(points, thickness + 2, color, alpha,
                        lambda mask, pts: cv2.polylines(mask, [pts], True, 255, thickness, cv2.LINE_AA))

    def witness(self, points, color, *, thin=False):
        points = self.project(points)
        self.line(points, _HALO, 192, 4 if thin else 5)
        self.line(points, color)
        for point in points:
            self.dot(point, _HALO, 4 if thin else 6, 220)
            self.dot(point, color, 2 if thin else 4)

    def _dashed_ray(self, ray):
        start, end = self.project(ray)
        length = np.linalg.norm(end - start)
        if length == 0:
            return
        direction = (end - start) / length
        for offset in np.arange(0, length, 17):
            points = start + np.array([offset, min(offset + 10, length)])[:, None] * direction
            self.line(np.rint(points).astype(np.int32), (235, 215, 112), 163)

    def _dashed_polygon(self, points, color, alpha, thickness=2, dash=9, gap=7):
        def draw(mask, polygon):
            for start, end in zip(polygon, np.roll(polygon, -1, axis=0)):
                length = np.linalg.norm(end - start)
                if length == 0:
                    continue
                direction = (end - start) / length
                for offset in np.arange(0, length, dash + gap):
                    a = np.rint(start + offset * direction).astype(int)
                    b = np.rint(start + min(offset + dash, length) * direction).astype(int)
                    cv2.line(mask, tuple(a), tuple(b), 255, thickness, cv2.LINE_AA)

        self._paint(points, thickness + 2, color, alpha, draw)

    def los_many(self, result):
        arc = result["front_arc_mm"]
        for ray in (arc["left_ray"], arc["right_ray"]):
            self._dashed_ray(ray)
        targets = [(target, target["status"]) for target in result["targets"] if target["status"] in _TRAY_COLORS]
        targets.extend((unit, "no_height") for unit in result["ignored_no_height_units"])
        for unit, status in targets:
            points, color = self.project(unit["corners_mm"]), _TRAY_COLORS[status]
            self.polygon(points, color, 76 if status == "clear" else 80)
            if unit.get("retained"):
                self._dashed_polygon(points, color, 238)
            else:
                self.polygon(points, color, 238, 2)
        for target, status in targets:
            if status == "clear":
                self.witness(target["line_mm"], _GREEN, thin=True)
        edge = self.project(arc["edge"])
        self.line(edge, _HALO, 220, 7)
        self.line(edge, _AMBER, 255, 3)

    def result(self, result):
        if result.get("mode") == "los_many" and result.get("status") == "ok":
            self.los_many(result)
            return
        if result.get("mode") == "move" or "poses" in result:
            self.move_range(result)
            return
        line = result.get("line_mm")
        if "point_a_mm" in result:
            self.tape([result["point_a_mm"], result["point_b_mm"]])
            return
        if line is not None:
            color = (153, 224, 96) if result.get("status") in ("ok", "clear") else (80, 145, 255)
            self.witness(line, color)

    def move_range(self, result):
        spans = result.get("spans", ())
        if isinstance(spans, SpanBatch) and len(spans):
            points, counts = spans.hull_points, spans.hull_counts
        else:
            polygons = ([span["hull_mm"] for span in spans] if len(spans)
                        else [pose["corners_mm"] for pose in result.get("poses", ())])
            points = [point for polygon in polygons for point in polygon]
            counts = [len(polygon) for polygon in polygons]
        if len(counts):
            projected = self.project(points)
            mask = np.zeros(self.bgra.shape[:2], np.uint8)
            for polygon in np.split(projected, np.cumsum(counts)[:-1]):
                cv2.fillConvexPoly(mask, polygon, 255)
            complete = result.get("geometry_complete", True)
            color = (206, 214, 72) if complete else _AMBER
            self.bgra[mask != 0] = (*color, 58 if complete else 52)
            contours, hierarchy = cv2.findContours(mask, cv2.RETR_CCOMP, cv2.CHAIN_APPROX_SIMPLE)
            for i, contour in enumerate(contours):
                dashed = not complete and hierarchy[0, i, 3] < 0
                lines = _contour_dashes(contour) if dashed else [contour]
                cv2.polylines(self.bgra, lines, not dashed, (*_HALO, 215), 5, cv2.LINE_AA)
                cv2.polylines(self.bgra, lines, not dashed, (*color, 255), 2, cv2.LINE_AA)
        if result.get("front_edge_mm"):
            edge = self.project(result["front_edge_mm"])
            self.line(edge, _HALO, 220, 7)
            self.line(edge, _AMBER, 255, 3)


def _contour_dashes(contour):
    """Sample by arc length so short raster edges do not restart the pattern."""
    points = np.vstack((contour[:, 0], contour[0]))
    lengths = np.r_[0., np.linalg.norm(np.diff(points, axis=0), axis=1).cumsum()]
    samples = np.arange(0, lengths[-1], 1.)
    pixels = np.column_stack([np.interp(samples, lengths, axis) for axis in points.T])
    pixels = np.rint(pixels).astype(np.int32)
    return [pixels[i:i+10] for i in range(0, len(pixels), 17)]


class QueryLayers:
    """Screen overlays cached only for the matching accepted geometry observation."""

    def __init__(self):
        self._key = self._result = self._overlay = None

    def _draw(self, canvas, queries, view, opacity_scale, screen_scale=1.):
        if queries.result is None or queries.result_request is None or not queries.result_current(view):
            return
        request, result = queries.result_request, queries.result
        key = (request["epoch"], request["view_revision"], canvas.shape[:2], screen_scale)
        if key != self._key or result is not self._result:
            scale = np.asarray(canvas.shape[1::-1]) / np.asarray(view.current.frame.shape[1::-1])

            def project(points):
                return transform_points(points, inverse) * scale

            try:
                inverse = inverse_projection(request["image_to_plane"])
                painter = _Overlay(canvas.shape[:2], project, screen_scale)
                painter.result(result)
            except ValueError:
                # Never publish a partially projected overlay.
                return
            self._key, self._result, self._overlay = key, result, painter.bgra
        pixels = self._overlay[:, :, 3] > 0
        source = self._overlay[pixels]
        _over(canvas, pixels, source[:, :3], source[:, 3:] * (opacity_scale / 255.0))

    def draw(self, preview, queries, view):
        self._draw(preview, queries, view, 0.6)

    def draw_bgra(self, bgra, queries, view, screen_scale=1.):
        self._draw(bgra, queries, view, 1.0, screen_scale)
