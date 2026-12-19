"""Owned Qt images and decoupled video / async mask-overlay / fast interactive rendering."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from functools import lru_cache
from pathlib import Path
from threading import Lock

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from PySide6.QtGui import QImage
from PySide6.QtQuick import QQuickImageProvider

from components.homography import transform_points
from components.registration.rule_state import retained_tray
from frontend.shared.layers import QueryLayers


def draw_terrain_prompt(rgba, draft, scale):
    if draft.mask is not None and draft.mask.shape == rgba.shape[:2]:
        rgba[draft.mask] = (130, 212, 92, 50)
    if draft.polygon_image is not None:
        polygon = np.rint(draft.polygon_image).astype(np.int32)
        cv2.polylines(rgba, [polygon], True, (28, 22, 14, 235), round(4 * scale), cv2.LINE_AA)
        cv2.polylines(rgba, [polygon], True, (150, 218, 100, 255), round(2 * scale), cv2.LINE_AA)
    radius = round(9 * scale)
    arm = round(4 * scale)
    for x, y, positive in draft.points:
        px, py = round(x), round(y)
        fill = (150, 218, 100, 255) if positive else (100, 120, 250, 255)
        ink = (28, 22, 14, 255)
        cv2.circle(rgba, (px, py), radius + 2, ink, -1, cv2.LINE_AA)
        cv2.circle(rgba, (px, py), radius, fill, -1, cv2.LINE_AA)
        cv2.line(rgba, (px - arm, py), (px + arm, py), ink, 2, cv2.LINE_AA)
        if positive:
            cv2.line(rgba, (px, py - arm), (px, py + arm), ink, 2, cv2.LINE_AA)

# Tightly harmonized team palettes in BGR so adjacent units remain distinguishable
# without drifting into the amber selection highlight or Recovery yellow-gold.
SIDE_A_BGR = (
    (224, 166, 76),
    (212, 146, 60),
    (232, 184, 96),
    (196, 130, 52),
    (216, 174, 114),
    (184, 152, 68),
)

SIDE_B_BGR = (
    (112, 94, 226),
    (102, 76, 210),
    (130, 108, 236),
    (122, 82, 232),
    (142, 98, 218),
    (108, 86, 222),
)

_UNBOUND_BGR = (
    (194, 174, 72),
    (126, 194, 110),
    (212, 148, 86),
    (124, 184, 214),
    (188, 130, 182),
    (152, 194, 112),
)

TERRAIN_KIND_BGR = {
    "blocking": (108, 104, 214),
    "difficult": (74, 178, 232),
    "obstacle": (196, 138, 92),
    "hill": (122, 188, 114),
    "decorative": (162, 174, 184),
}

# Unified high-contrast selection highlight (Amber in BGR), distinct from side A blue / side B red
SELECTION_BGR = (77, 201, 255)
_TARGET_BGR = (153, 211, 54)


def draw_numbered_vertices(rgba, points, scale, *, fill, outline):
    height, width = rgba.shape[:2]
    node_r = max(10, round(11.0 * scale))
    font = ui_font(max(13, round(14 * scale)), bold=True)
    for idx, (px, py) in enumerate(points, start=1):
        cv2.circle(rgba, (int(px), int(py)), node_r + 2, outline, -1, cv2.LINE_AA)
        cv2.circle(rgba, (int(px), int(py)), node_r, fill, -1, cv2.LINE_AA)
        label = str(idx)
        bbox = font.getbbox(label)
        tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
        x0 = max(0, int(px - node_r))
        y0 = max(0, int(py - node_r))
        x1 = min(width, x0 + node_r * 2)
        y1 = min(height, y0 + node_r * 2)
        if x1 > x0 and y1 > y0:
            pil_roi = Image.fromarray(rgba[y0:y1, x0:x1], "RGBA")
            ImageDraw.Draw(pil_roi).text(
                ((x1 - x0 - tw) // 2 - bbox[0], (y1 - y0 - th) // 2 - bbox[1]),
                label, font=font, fill=(28, 22, 14, 255),
            )
            rgba[y0:y1, x0:x1] = np.asarray(pil_roi)


@lru_cache(maxsize=16)
def ui_font(size, bold=True):
    fonts_dir = Path("C:/Windows/Fonts")
    candidates = ("seguisb.ttf", "segoeui.ttf", "msyhbd.ttc", "msyh.ttc") if bold else ("segoeui.ttf", "msyh.ttc")
    for name in candidates:
        path = fonts_dir / name
        if path.is_file():
            try:
                return ImageFont.truetype(str(path), size)
            except OSError:
                continue
    return ImageFont.load_default()


def bgr_hex(bgr):
    return f"#{int(bgr[2]):02x}{int(bgr[1]):02x}{int(bgr[0]):02x}"


def _empty_argb():
    img = QImage(1, 1, QImage.Format_ARGB32)
    img.fill(0)
    return img


def unit_list_side(state, unit_id, *, default="A", missing=""):
    unit = state.units.units.get(unit_id)
    if unit is None:
        return missing
    return state.units.types.get(unit["type_id"], {}).get("list_id", default)


def unit_badge_label(state, unit_id):
    """Resolve a readable army-list name for the expanded badge."""
    if not unit_id:
        return ""
    unit = state.units.units.get(unit_id)
    if unit is None:
        return str(unit_id)
    catalog = state.units.types.get(unit["type_id"], {})
    name = str(catalog.get("unit_name") or "").strip()
    if not name:
        name = str(catalog.get("name") or "").strip()
    return name or str(unit_id)


def _object_color(object_id, side):
    palette = SIDE_A_BGR if side == "A" else SIDE_B_BGR if side == "B" else _UNBOUND_BGR
    return palette[(object_id - 1) % len(palette)]


def measure_pill_box(text, scale, has_dot=True):
    """Measure frame-space capsule bounds matching QML BoardBadges proportions."""
    text = str(text)
    font_px = max(14, round(15.5 * scale))
    font = ui_font(font_px, bold=True)
    bbox = font.getbbox(text)
    text_w = max(14, bbox[2] - bbox[0])
    pad_x = max(8, round(9.0 * scale))
    dot_d = max(7, round(8.0 * scale)) if has_dot else 0
    dot_gap = max(5, round(5.5 * scale)) if has_dot else 0
    box_w = pad_x * 2 + text_w + (dot_d + dot_gap if has_dot else 0) + 4
    box_h = max(22, round(24.0 * scale))
    return int(box_w), int(box_h)


def draw_pill_tag(rgba, text, x, y, scale, *, border_bgr=(77, 201, 255), fill_bgra=(34, 25, 16, 235), text_bgra=(247, 243, 237, 255)):
    """Draw a crisp anti-aliased rounded pill tag directly onto a BGRA canvas ROI."""
    text = str(text)
    font_px = max(14, round(15.5 * scale))
    font = ui_font(font_px, bold=True)
    bbox = font.getbbox(text)
    tw = max(10, bbox[2] - bbox[0])
    th = max(12, bbox[3] - bbox[1])
    pad_x = max(8, round(8.5 * scale))
    pad_y = max(5, round(5.5 * scale))
    bw = tw + pad_x * 2
    bh = th + pad_y * 2
    h, w = rgba.shape[:2]
    x0 = max(4, min(w - bw - 4, int(round(x))))
    y0 = max(4, min(h - bh - 4, int(round(y))))
    x1 = min(w - 1, x0 + bw)
    y1 = min(h - 1, y0 + bh)
    if x1 <= x0 or y1 <= y0:
        return
    roi = rgba[y0:y1, x0:x1]
    pil_roi = Image.fromarray(roi, "RGBA")
    draw = ImageDraw.Draw(pil_roi)
    radius = min((x1 - x0) // 2, (y1 - y0) // 2)
    draw.rounded_rectangle(
        [0, 0, x1 - x0 - 1, y1 - y0 - 1],
        radius=radius,
        fill=fill_bgra,
        outline=(*border_bgr, 245),
        width=max(1, round(1.3 * scale)),
    )
    tx = (x1 - x0 - tw) // 2 - bbox[0]
    ty = (y1 - y0 - th) // 2 - bbox[1]
    draw.text((tx, ty), text, font=font, fill=text_bgra)
    rgba[y0:y1, x0:x1] = np.asarray(pil_roi)


def _rect_overlap(a, b):
    ix0 = max(a[0], b[0])
    iy0 = max(a[1], b[1])
    ix1 = min(a[2], b[2])
    iy1 = min(a[3], b[3])
    return max(0, ix1 - ix0) * max(0, iy1 - iy0)


def _rect_distance(box, target):
    dx = max(target[0] - box[2], box[0] - target[2], 0)
    dy = max(target[1] - box[3], box[1] - target[3], 0)
    return float((dx * dx + dy * dy) ** 0.5)


def clamped_rectangle(x0, y0, x1, y1, size):
    width, height = size
    left, right = sorted((min(max(x0, 0), width - 1), min(max(x1, 0), width - 1)))
    top, bottom = sorted((min(max(y0, 0), height - 1), min(max(y1, 0), height - 1)))
    return [[left, top], [right, top], [right, bottom], [left, bottom]]


def _place_label_box(unit_box, box_w, box_h, frame_w, frame_h, scale, integral, ds, placed_boxes):
    ux0, uy0, ux1, uy1 = unit_box
    umx = (ux0 + ux1) * 0.5
    umy = (uy0 + uy1) * 0.5
    max_x = max(4, frame_w - box_w - 4)
    max_y = max(4, frame_h - box_h - 4)
    margin = max(4, round(4.5 * scale))
    ih, iw = integral.shape[0] - 1, integral.shape[1] - 1

    def occ_score(x, y):
        qx0 = max(0, (x - margin) // ds)
        qy0 = max(0, (y - margin) // ds)
        qx1 = min(iw, (x + box_w + margin + ds - 1) // ds)
        qy1 = min(ih, (y + box_h + margin + ds - 1) // ds)
        if qx1 <= qx0 or qy1 <= qy0:
            return 0
        return int(integral[qy1, qx1] - integral[qy0, qx1] - integral[qy1, qx0] + integral[qy0, qx0])

    best_box = None
    best_score = None
    gaps = (round(7 * scale), round(16 * scale), round(28 * scale), round(40 * scale))

    for ring_idx, gap in enumerate(gaps):
        candidates = (
            (umx - box_w * 0.5, uy0 - gap - box_h, 0.0),      # top-center
            (umx - box_w * 0.5, uy1 + gap, 1.0),              # bottom-center
            (ux0 - gap - box_w, umy - box_h * 0.5, 2.0),      # left-center
            (ux1 + gap, umy - box_h * 0.5, 2.5),              # right-center
            (ux0, uy0 - gap - box_h, 3.0),                    # top-left
            (ux1 - box_w, uy0 - gap - box_h, 3.2),            # top-right
            (ux0, uy1 + gap, 3.5),                            # bottom-left
            (ux1 - box_w, uy1 + gap, 3.7),                    # bottom-right
            (ux0 - gap - box_w, uy0, 4.0),                    # left-top
            (ux0 - gap - box_w, uy1 - box_h, 4.2),            # left-bottom
            (ux1 + gap, uy0, 4.4),                            # right-top
            (ux1 + gap, uy1 - box_h, 4.6),                    # right-bottom
        )
        if ring_idx >= 2:
            candidates = candidates + (
                (ux0 - gap - box_w, uy0 - gap - box_h, 5.0),
                (ux1 + gap, uy0 - gap - box_h, 5.2),
                (ux0 - gap - box_w, uy1 + gap, 5.4),
                (ux1 + gap, uy1 + gap, 5.6),
            )

        found_clean_in_ring = False
        for raw_x, raw_y, dir_bias in candidates:
            x = int(max(4, min(max_x, round(raw_x))))
            y = int(max(4, min(max_y, round(raw_y))))
            cand = (x, y, x + box_w, y + box_h)
            dist = _rect_distance(cand, unit_box)
            if dist > 40 * scale:
                continue
            padded = (x - margin, y - margin, x + box_w + margin, y + box_h + margin)
            lbl_overlap = sum(_rect_overlap(padded, prev) for prev in placed_boxes)
            occ_blocks = occ_score(x, y)
            score = lbl_overlap * 10000.0 + occ_blocks * 250.0 + dist * 1.2 + dir_bias
            if best_score is None or score < best_score:
                best_score = score
                best_box = cand
            if lbl_overlap == 0 and occ_blocks == 0:
                found_clean_in_ring = True
        if found_clean_in_ring:
            break

    if best_box is None:
        x = int(max(4, min(max_x, round(umx - box_w * 0.5))))
        y = int(max(4, min(max_y, round(umy - box_h * 0.5))))
        best_box = (x, y, x + box_w, y + box_h)
        if _rect_distance(best_box, unit_box) > 40 * scale:
            return None  # No visible anchor for an off-board unit.
    return best_box


def place_badges(entries, occ, frame_w, frame_h, scale, *, pre_placed=()):
    """Place unit badges with 1/4-res integral occupancy & collision avoidance.

    Each entry is (area, unit_box, label, dot_bgr, border_bgr, object_id, active).
    Returns list of (box, entry, leader_dist).
    """
    if not entries:
        return []
    ds = 4
    small_w, small_h = max(1, frame_w // ds), max(1, frame_h // ds)
    occ_small = cv2.resize(occ, (small_w, small_h), interpolation=cv2.INTER_AREA)
    integral = cv2.integral((occ_small > 0).astype(np.uint8))

    placed_boxes = list(pre_placed)
    results = []
    # Smaller / inner cluster units claim close open pockets first.
    for entry in sorted(entries, key=lambda item: (item[0], item[1][1], item[1][0])):
        _, unit_box, label, dot_bgr, _, _, _ = entry
        bw, bh = measure_pill_box(label, scale, has_dot=dot_bgr is not None)
        box = _place_label_box(unit_box, bw, bh, frame_w, frame_h, scale, integral, ds, placed_boxes)
        if box is None:
            continue
        placed_boxes.append(box)
        dist = _rect_distance(box, unit_box)
        results.append((box, entry, dist))
    return results


def draw_corner_brackets(frame, x, y, right, bottom, color, thickness, span):
    span = max(6, min(span, (right - x) // 3, (bottom - y) // 3))
    for cx, cy, dx, dy in (
        (x, y, 1, 1),
        (right, y, -1, 1),
        (x, bottom, 1, -1),
        (right, bottom, -1, -1),
    ):
        cv2.line(frame, (cx, cy), (cx + dx * span, cy), color, thickness, cv2.LINE_AA)
        cv2.line(frame, (cx, cy), (cx, cy + dy * span), color, thickness, cv2.LINE_AA)


def badge_dict(box, width, height, label, dot_bgr, border_bgr, *, kind="unit", object_id=-1, unit_id="",
               name="", active=False, unconfirmed=False, opacity=1., unit_box=None):
    return {
        "x": float(box[0] / width),
        "y": float(box[1] / height),
        "w": float((box[2] - box[0]) / width),
        "h": float((box[3] - box[1]) / height),
        "text": str(label),
        # Replay bounds may be NumPy scalars, which QML cannot use as numbers.
        "unitBounds": [float(v / dim) for v, dim in zip(unit_box, (width, height, width, height))]
                      if unit_box is not None else [],
        "fullText": f"{unit_id} · {name}" if unit_id and name and name != unit_id else str(label),
        "opacity": opacity,
        "dot": bgr_hex(dot_bgr) if dot_bgr is not None else "",
        "border": bgr_hex(border_bgr),
        "kind": kind,
        "objectId": int(object_id),
        "unitId": str(unit_id),
        "active": bool(active),
        "unconfirmed": bool(unconfirmed),
    }


def draw_dashed_poly(canvas, points, color, *, halo=(26, 20, 12), thickness=2, dash=9, gap=6):
    pts = np.asarray(points, dtype=float)
    n = len(pts)
    for i in range(n):
        p0, p1 = pts[i], pts[(i + 1) % n]
        vec = p1 - p0
        length = float(np.hypot(vec[0], vec[1]))
        if length < 1e-3:
            continue
        unit = vec / length
        pos = 0.0
        while pos < length:
            end = min(length, pos + dash)
            a = tuple(np.rint(p0 + unit * pos).astype(int))
            b = tuple(np.rint(p0 + unit * end).astype(int))
            cv2.line(canvas, a, b, halo, thickness + 2, cv2.LINE_AA)
            cv2.line(canvas, a, b, color, thickness, cv2.LINE_AA)
            pos += dash + gap


def _retained_image_tray(state, prediction, object_id):
    if state.stage != "playback" or state.mode != "live" or state.board.image_to_plane is None:
        return None
    return retained_tray(prediction, state.tracking, object_id, state.units.bindings.get(object_id),
                         state.board.calibration_version, image_to_plane=state.board.image_to_plane)


def _bake_static_overlay(state, size, *, selected, masks, trays, labels=True, terrain=True,
                         selected_terrain="", focus=frozenset(), clear_ids=frozenset()):
    """Build transparent BGRA overlay (terrain + masks + trays) & crisp QML badge coords."""
    width, height = size
    scale = max(1.0, height / 720.0)
    rgba = np.zeros((height, width, 4), np.uint8)
    has_terrain = (
        terrain
        and state.stage in ("register", "playback")
        and state.board.homography is not None
        and bool(state.rules.terrain)
    )
    prediction = state.current.prediction
    has_units = prediction is not None and (masks or trays or labels)
    if not has_terrain and not has_units:
        return None, []

    badges = []
    pre_placed = []

    if has_terrain:
        matrix = state.board.homography["matrix"]
        for item in state.rules.terrain:
            polygon = (transform_points(item["polygon_source"], matrix)
                       if item.get("polygon_source") is not None else np.asarray(item["polygon_image"]))
            points = np.clip(np.rint(polygon), -1_000_000_000, 1_000_000_000).astype(np.int32)
            if len(points) >= 3:
                tid = str(item.get("terrain_id") or "")
                is_sel_terrain = state.stage == "register" and bool(selected_terrain) and tid == selected_terrain
                bgr = TERRAIN_KIND_BGR.get(item.get("kind"), (162, 174, 184))
                if is_sel_terrain:
                    cv2.fillPoly(rgba, [points], (*bgr, 76))
                    cv2.polylines(rgba, [points], True, (14, 22, 28, 235), max(4, round(4.8 * scale)), cv2.LINE_AA)
                    cv2.polylines(rgba, [points], True, (*SELECTION_BGR, 255), max(2, round(2.6 * scale)), cv2.LINE_AA)
                else:
                    cv2.fillPoly(rgba, [points], (*bgr, 40))
                    cv2.polylines(rgba, [points], True, (14, 22, 28, 195), max(3, round(3.4 * scale)), cv2.LINE_AA)
                    cv2.polylines(rgba, [points], True, (*bgr, 235), max(1, round(1.8 * scale)), cv2.LINE_AA)
                if labels:
                    center = points.mean(axis=0)
                    label = item.get("label") or tid or "Terrain"
                    bw, bh = measure_pill_box(label, scale * 0.92, has_dot=True)
                    bx = int(max(4, min(width - bw - 4, round(center[0] - bw * 0.5))))
                    by = int(max(4, min(height - bh - 4, round(center[1] - bh * 0.5))))
                    t_box = (bx, by, bx + bw, by + bh)
                    pre_placed.append(t_box)
                    badges.append(badge_dict(
                        t_box, width, height, label, bgr,
                        SELECTION_BGR if is_sel_terrain else bgr,
                        kind="terrain", unit_id=tid, active=is_sel_terrain,
                    ))

    if not has_units:
        return rgba, badges

    occ = np.zeros((height, width), np.uint8)
    bindings = state.units.bindings
    unconfirmed_ids = set(state.registration_unconfirmed) if state.stage == "register" else set()
    pred_trays = prediction.get("trays", {})
    items, retained_items = [], []

    for object_id, mask in zip(prediction["object_ids"], prediction["masks"]):
        unit_id = bindings.get(object_id, "")
        side = unit_list_side(state, unit_id)
        color = _object_color(object_id, side)
        opacity = .42 if focus and unit_id not in focus else 1.
        is_reg_selected = state.stage == "register" and object_id == selected

        mask_arr = mask
        if mask_arr.shape != (height, width):
            mask_arr = cv2.resize(mask_arr.astype(np.uint8), (width, height), interpolation=cv2.INTER_NEAREST) != 0

        ys = np.flatnonzero(mask_arr.any(axis=1))
        xs = np.flatnonzero(mask_arr.any(axis=0))
        x0 = y0 = x1 = y1 = None
        if len(xs):
            x0, y0, x1, y1 = int(xs[0]), int(ys[0]), int(xs[-1]) + 1, int(ys[-1]) + 1
            sub = mask_arr[y0:y1, x0:x1].astype(np.uint8)
            occ[y0:y1, x0:x1][sub != 0] = 1
            if masks:
                if unit_id not in clear_ids:
                    roi = rgba[y0:y1, x0:x1]
                    roi[sub != 0] = (*color, round(76 * opacity))
                contours, _ = cv2.findContours(sub, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE, offset=(x0, y0))
                contour = SELECTION_BGR if is_reg_selected else color
                cv2.drawContours(rgba, contours, -1, (*contour, round(200 * opacity)),
                                 max(1, round(scale)), cv2.LINE_AA)

        tray = pred_trays.get(object_id)
        if tray is not None:
            polygon = np.clip(np.rint(np.asarray(tray["corners_image"])), -1_000_000_000, 1_000_000_000).astype(np.int32)
            if len(polygon):
                cv2.fillPoly(occ, [polygon], 1)
                tx0, ty0 = int(polygon[:, 0].min()), int(polygon[:, 1].min())
                tx1, ty1 = int(polygon[:, 0].max()) + 1, int(polygon[:, 1].max()) + 1
                x0 = tx0 if x0 is None else min(x0, tx0)
                y0 = ty0 if y0 is None else min(y0, ty0)
                x1 = tx1 if x1 is None else max(x1, tx1)
                y1 = ty1 if y1 is None else max(y1, ty1)
            if trays and len(polygon):
                cv2.polylines(rgba, [polygon], True, (12, 20, 26, round(215 * opacity)), max(3, round(3.8 * scale)), cv2.LINE_AA)
                cv2.polylines(rgba, [polygon], True, (*color, round(255 * opacity)), max(2, round(2.0 * scale)), cv2.LINE_AA)
        elif trays:
            held = _retained_image_tray(state, prediction, object_id)
            if held is not None:
                corners = np.asarray(held["corners_image"])
                draw_dashed_poly(rgba, corners, (*color, round(185 * opacity)), halo=(12, 20, 26, round(135 * opacity)),
                                  thickness=max(2, round(2 * scale)), dash=round(9 * scale), gap=round(8 * scale))
                if labels and unit_id:
                    left, top = np.floor(corners.min(axis=0)).astype(int)
                    right, bottom = np.ceil(corners.max(axis=0)).astype(int) + 1
                    unit_box = (max(0, left), max(0, top), min(width, right), min(height, bottom))
                    if unit_box[0] < unit_box[2] and unit_box[1] < unit_box[3]:
                        area = (unit_box[2] - unit_box[0]) * (unit_box[3] - unit_box[1])
                        retained_items.append((area, unit_box, unit_id, None, color, object_id, False))

        if labels and x0 is not None:
            unit_box = (max(0, x0), max(0, y0), min(width, x1), min(height, y1))
            area = max(1, (unit_box[2] - unit_box[0]) * (unit_box[3] - unit_box[1]))
            label = unit_id or f"Mask {object_id}"
            dot = SIDE_A_BGR[0] if side == "A" else SIDE_B_BGR[0] if side == "B" else None
            items.append((area, unit_box, label, dot, SELECTION_BGR if is_reg_selected else color, object_id, is_reg_selected))

    if labels:
        # Avoid covering registration prompt pins as well.
        if state.stage == "register":
            pin_occ_r = max(12, round(14 * scale))
            for prompt in state.registration_prompts:
                if prompt["object_id"] == selected:
                    px, py = (int(round(v)) for v in prompt["point"])
                    cv2.circle(occ, (px, py), pin_occ_r, 1, -1)

        placed = place_badges(items, occ, width, height, scale, pre_placed=pre_placed)
        groups = [("unit", placed)]
        if retained_items:
            # Keep the current mask badges where they would otherwise be.
            occupied = pre_placed + [box for box, _, _ in placed]
            groups.append(("retained_tray", place_badges(retained_items, occ, width, height, scale,
                                                        pre_placed=occupied)))
        for kind, group in groups:
            for box, entry, dist in group:
                _, unit_box, label, dot, border_bgr, object_id, is_active = entry
                uid = bindings.get(object_id, "")
                opacity = .42 if focus and uid not in focus else 1.
                badges.append(badge_dict(
                    box, width, height, label, dot, border_bgr,
                    kind=kind, object_id=object_id, unit_id=uid, unit_box=unit_box,
                    name=unit_badge_label(state, uid), opacity=opacity,
                    active=is_active, unconfirmed=object_id in unconfirmed_ids,
                ))

    return rgba, badges


class BoardImages(QQuickImageProvider):
    def __init__(self):
        super().__init__(QQuickImageProvider.Image)
        self._lock = Lock()
        self._empty = _empty_argb()
        self._images = {key: self._empty for key in ("video", "overlay", "interactive")}
        self._images.update({f"audience_{key}": QImage() for key in self._images})

    def publish(self, frame, kind="video"):
        if frame is None:
            image = QImage() if kind.startswith("audience_") else self._empty
        elif isinstance(frame, QImage):
            image = QImage(frame)
        else:
            arr = np.ascontiguousarray(frame)
            height, width = arr.shape[:2]
            fmt = QImage.Format_ARGB32 if arr.ndim == 3 and arr.shape[2] == 4 else QImage.Format_BGR888
            image = QImage(arr.data, width, height, arr.strides[0], fmt).copy()
        with self._lock:
            self._images[kind] = image

    def share_with_audience(self, kind):
        with self._lock:
            self._images[f"audience_{kind}"] = QImage(self._images[kind])

    def requestImage(self, image_id, size, requested_size):
        with self._lock:
            kind = image_id.partition("/")[0]
            if kind.isdecimal():  # Original image://match/<revision> URLs.
                kind = "video"
            return QImage(self._images[kind]) if kind in self._images else QImage()


class _InteractiveCache:
    def __init__(self):
        self.key = self.bounds_key = self.selection = self.target = None
        self.query_layers = QueryLayers()


class BoardRenderer:
    def __init__(self):
        self._overlay_key = self._in_flight_key = self._display_intent = None
        self._pending_overlay = None
        self._future = None
        self._closed = False
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="qt-overlay")
        self.interactive = _InteractiveCache()
        self.reset_audience()
        self.badges = []
        self.hit_units = None

    def reset_audience(self):
        self.audience_interactive = _InteractiveCache()
        self.audience_badges = []
        self._audience_overlay_key = None

    def audience_overlay(self, state, *, trays, labels, terrain, focus, clear_ids):
        # B08 still has the committed calibration and rectified observation.
        if state.stage == "recalibrate":
            state = replace(state, stage="playback", mode="live")
        options = dict(selected=None, masks=False, trays=trays, labels=labels, terrain=terrain,
                       selected_terrain=None, focus=focus, clear_ids=clear_ids)
        key = self.overlay_key(state, **options)
        if key == self._audience_overlay_key:
            return False, None
        # The operator may still be displaying a masked result from an older intent.
        layer, self.audience_badges = _bake_static_overlay(state, state.current.frame.shape[1::-1], **options)
        self._audience_overlay_key = key
        return True, layer

    def close(self):
        if self._closed:
            return
        self._closed = True
        self.suspend_overlay()
        if self._future is not None:
            self._future.cancel()
        self._executor.shutdown(wait=False, cancel_futures=True)

    @staticmethod
    def overlay_key(state, *, selected, masks, trays, labels=True, terrain=True, selected_terrain="",
                    focus=frozenset(), clear_ids=frozenset()):
        size = state.current.frame.shape[1::-1]
        return (
            state.source_ref.generation,
            state.current.overlay_epoch,
            selected,
            focus, clear_ids,
            selected_terrain if state.stage == "register" else "",
            size,
            state.stage,
            state.mode,
            masks,
            trays,
            labels,
            terrain,
            state.board.calibration_version,
            tuple((item.get("terrain_id"), item.get("label"), item.get("kind"), item.get("height"))
                  for item in state.rules.terrain),
            tuple((object_id, unit_id, unit_list_side(state, unit_id),
                   unit_badge_label(state, unit_id) if labels else "")
                  for object_id, unit_id in sorted(state.units.bindings.items())),
            state.registration_unconfirmed if state.stage == "register" else (),
            tuple(prompt["click_id"] for prompt in state.registration_prompts) if state.stage == "register" else (),
            state.current.view_revision,
        )

    @property
    def overlay_ready(self):
        return self._future is not None and self._future.done()

    def _start_pending(self):
        if self._closed or self._future is not None or self._pending_overlay is None:
            return
        key, args = self._pending_overlay
        self._pending_overlay = None
        self._in_flight_key = key
        self._future = self._executor.submit(self._bake_task, key, args)

    @staticmethod
    def _bake_task(key, args):
        state, size, selected, masks, trays, labels, terrain, selected_terrain, focus, clear_ids = args
        rgba, badges = _bake_static_overlay(
            state, size, selected=selected, masks=masks, trays=trays,
            labels=labels, terrain=terrain, selected_terrain=selected_terrain, focus=focus, clear_ids=clear_ids,
        )
        hit_units = None
        prediction = state.current.prediction
        if prediction is not None:
            if state.stage == "playback" and state.mode == "live":
                retained_trays = {obj: tray for obj in prediction.get("tray_errors", ())
                                  if (tray := _retained_image_tray(state, prediction, obj)) is not None}
                hit_prediction = ({**prediction, "trays": {**prediction.get("trays", {}), **retained_trays}}
                                  if retained_trays else prediction)
                hit_units = hit_prediction, state.units.bindings
            elif masks or trays or labels:
                hit_units = prediction, state.units.bindings
        return key, rgba, badges, hit_units

    def sync_overlay(self, state, *, selected, masks, trays, labels=True, terrain=True, selected_terrain="",
                     focus=frozenset(), clear_ids=frozenset(), synchronous=False):
        """Return (updated, overlay_rgba_or_None); updates self.badges in lockstep."""
        if self._closed:
            return False, None
        key = self.overlay_key(
            state, selected=selected, masks=masks, trays=trays,
            labels=labels, terrain=terrain, selected_terrain=selected_terrain, focus=focus, clear_ids=clear_ids,
        )
        # Only the observation revision may lag during continuous playback.
        self._display_intent = key[:-1]
        self._pending_overlay = None
        # A new LOS layer must never coexist with the previous mask fill.
        synchronous = (synchronous or not state.playing
                       or (self._overlay_key is None and bool(clear_ids))
                       or (self._overlay_key is not None and self._overlay_key[4] != clear_ids)
                       or (self._overlay_key is not None and self._overlay_key[:2] != key[:2])
                       or (self._in_flight_key is not None and self._in_flight_key[:2] != key[:2]))
        if synchronous:
            # In-flight work predates the synchronous display state.
            self._in_flight_key = None
        if key == self._overlay_key:
            self._in_flight_key = None
            return False, None
        args = (state, state.current.frame.shape[1::-1], selected, masks, trays, labels, terrain, selected_terrain, focus, clear_ids)
        if synchronous:
            self._overlay_key, rgba, self.badges, self.hit_units = self._bake_task(key, args)
            return True, rgba
        if key != self._in_flight_key:
            self._pending_overlay = (key, args)
            self._start_pending()
        return False, None

    def suspend_overlay(self):
        """Drop queued Live work while Replay owns the visible board."""
        self._pending_overlay = self._in_flight_key = self._display_intent = None

    def poll_overlay(self, current_generation, overlay_epoch):
        if self._closed or not self.overlay_ready:
            return False, None
        future, self._future = self._future, None
        in_flight_key, self._in_flight_key = self._in_flight_key, None
        try:
            key, rgba, badges, hit_units = future.result()
        except Exception:
            self._start_pending()
            return False, None
        if (key != in_flight_key or key[:-1] != self._display_intent
                or key[:2] != (current_generation, overlay_epoch) or key == self._overlay_key):
            self._start_pending()
            return False, None
        self._overlay_key = key
        self.badges = badges
        self.hit_units = hit_units
        self._start_pending()
        return True, rgba

    @staticmethod
    def _selection_bounds(cache, state, selected, target):
        size = state.current.frame.shape[1::-1]
        key = (state.source_ref.generation, state.current.view_revision, selected, target, size, state.stage, state.mode)
        if key != cache.bounds_key:
            cache.selection = cache.target = None
            prediction = state.current.prediction
            if prediction is not None and state.stage == "playback" and (selected is not None or target is not None):
                for object_id, mask in zip(prediction["object_ids"], prediction["masks"]):
                    if object_id in (selected, target):
                        ys = np.flatnonzero(mask.any(axis=1))
                        xs = np.flatnonzero(mask.any(axis=0))
                        if len(xs):
                            bounds = (int(xs[0]), int(ys[0]), int(xs[-1]), int(ys[-1]))
                            held = _retained_image_tray(state, prediction, object_id)
                            if held is not None:
                                points = np.asarray(held["corners_image"])
                                left, top = np.floor(points.min(axis=0)).astype(int)
                                right, bottom = np.ceil(points.max(axis=0)).astype(int)
                                bounds = (min(bounds[0], left), min(bounds[1], top),
                                          max(bounds[2], right), max(bounds[3], bottom))
                            if object_id == selected:
                                cache.selection = bounds
                            else:
                                cache.target = bounds
            cache.bounds_key = key

    def render_interactive(self, state, *, selected, target=None, queries=None, trays=True,
                           corners=(), points=(), flow=None, temporary_facing=False, viewport=None, audience=False):
        """Lightweight vector / corner / query overlay built only when interactive inputs change."""
        cache = self.audience_interactive if audience else self.interactive
        flow_key = flow.interactive_key(state) if flow is not None else None
        # Live tools own facing even before their first current result arrives.
        has_fronts = bool(trays and state.current.prediction is not None and state.rules.fronts
                          and not temporary_facing)
        has_query = (queries is not None and queries.result is not None and queries.result_request is not None
                     and queries.result_current(state))
        screen_scale = (viewport[0] / state.current.frame.shape[1]
                        if viewport and has_query and "point_a_mm" in queries.result else 1.)
        recovery_only = (state.stage == "playback" and flow_key is not None and flow_key[0] == "recovery"
                         and selected is None and target is None and queries is None and not has_fronts)
        key = (
            state.source_ref.generation,
            state.current.frame.shape[:2] if recovery_only else state.current.view_revision,
            selected,
            target,
            trays,
            has_fronts, screen_scale,
            (queries.epoch, id(queries.result)) if has_query else None,
            tuple(prompt["click_id"] for prompt in state.registration_prompts) if state.stage == "register" else (),
            repr(corners) if state.stage == "table" else None,
            tuple(map(tuple, points)) if state.stage == "table" else (),
            state.stage,
            state.board.calibration_version,
            flow_key,
        )
        if key == cache.key:
            return False, None
        cache.key = key

        base_frame = state.source_image if (flow is not None and flow.kind(state) == "recalibrate") else state.current.frame
        width, height = base_frame.shape[1::-1]
        scale = max(1.0, height / 720.0)
        self._selection_bounds(cache, state, selected, target)

        has_prompts = state.stage == "register" and bool(state.registration_prompts)
        has_corners = state.stage == "table" and (bool(corners) or bool(points))
        has_flow = flow is not None and flow.has_interactive(state)

        if not (cache.selection or cache.target or has_fronts or has_prompts or has_corners or has_query or has_flow):
            return True, None

        rgba = np.zeros((height, width, 4), np.uint8)

        if cache.selection is not None:
            x, y, right, bottom = cache.selection
            pad = max(5, round(5.5 * scale))
            bx1, by1, bx2, by2 = x - pad, y - pad, right + pad, bottom + pad
            cv2.rectangle(rgba, (bx1, by1), (bx2, by2), (14, 22, 28, 235), max(4, round(5.0 * scale)), cv2.LINE_AA)
            cv2.rectangle(rgba, (bx1, by1), (bx2, by2), (*SELECTION_BGR, 255), max(2, round(2.0 * scale)), cv2.LINE_AA)
            draw_corner_brackets(rgba, bx1, by1, bx2, by2, (255, 255, 255, 255), max(2, round(2.4 * scale)), round(14 * scale))

        if cache.target is not None:
            x, y, right, bottom = cache.target
            pad = max(4, round(4.5 * scale))
            bx1, by1, bx2, by2 = x - pad, y - pad, right + pad, bottom + pad
            cv2.rectangle(rgba, (bx1, by1), (bx2, by2), (14, 26, 22, 235), max(4, round(4.4 * scale)), cv2.LINE_AA)
            cv2.rectangle(rgba, (bx1, by1), (bx2, by2), (*_TARGET_BGR, 255), max(2, round(2.0 * scale)), cv2.LINE_AA)

        if has_query:
            cache.query_layers.draw_bgra(rgba, queries, state, screen_scale)

        if has_fronts:
            trays_map = state.current.prediction.get("trays", {})
            matrix = state.board.homography["matrix"]
            for object_id in trays_map:
                front = state.rules.fronts.get(object_id)
                if front is not None and front.get("source_ray") is not None:
                    ray = np.rint(transform_points(front["source_ray"], matrix)).astype(int)
                    cv2.arrowedLine(rgba, tuple(ray[0]), tuple(ray[1]), (14, 24, 20, 230),
                                    max(4, round(4.4 * scale)), cv2.LINE_AA, tipLength=0.3)
                    cv2.arrowedLine(rgba, tuple(ray[0]), tuple(ray[1]), (153, 211, 54, 255),
                                    max(2, round(2.4 * scale)), cv2.LINE_AA, tipLength=0.3)

        if has_prompts:
            pin_r = max(7, round(8.5 * scale))
            arm = max(3, round(4.0 * scale))
            stroke = max(2, round(2.0 * scale))
            for prompt in state.registration_prompts:
                if prompt["object_id"] == selected:
                    cx, cy = (int(round(v)) for v in prompt["point"])
                    fill = (153, 211, 54, 255) if prompt["positive"] else (82, 74, 217, 255)
                    cv2.circle(rgba, (cx, cy), pin_r + 2, (14, 22, 28, 245), -1, cv2.LINE_AA)
                    cv2.circle(rgba, (cx, cy), pin_r, fill, -1, cv2.LINE_AA)
                    cv2.circle(rgba, (cx, cy), pin_r, (255, 255, 255, 255), stroke, cv2.LINE_AA)
                    cv2.line(rgba, (cx - arm, cy), (cx + arm, cy), (255, 255, 255, 255), stroke, cv2.LINE_AA)
                    if prompt["positive"]:
                        cv2.line(rgba, (cx, cy - arm), (cx, cy + arm), (255, 255, 255, 255), stroke, cv2.LINE_AA)

        if corners:
            polygon = np.rint(list(corners.values())).astype(np.int32)
            cv2.polylines(rgba, [polygon], True, (14, 22, 28, 235), max(5, round(5.2 * scale)), cv2.LINE_AA)
            cv2.polylines(rgba, [polygon], True, (*SELECTION_BGR, 255), max(2, round(2.6 * scale)), cv2.LINE_AA)
            node_r = max(6, round(7.5 * scale))
            for name, point in corners.items():
                px, py = (int(round(v)) for v in point)
                cv2.circle(rgba, (px, py), node_r + 2, (14, 22, 28, 245), -1, cv2.LINE_AA)
                cv2.circle(rgba, (px, py), node_r, (255, 255, 255, 255), -1, cv2.LINE_AA)
                cv2.circle(rgba, (px, py), max(3, round(3.8 * scale)), (*SELECTION_BGR, 255), -1, cv2.LINE_AA)
                bx = max(6, min(width - 44, px + node_r + 6))
                by = max(6, min(height - 32, py - round(24 * scale)))
                draw_pill_tag(rgba, name, bx, by, scale, border_bgr=SELECTION_BGR)
        elif points:
            pts = np.rint(list(points)).astype(np.int32)
            if len(pts) >= 2:
                cv2.polylines(rgba, [pts], False, (14, 22, 28, 230), max(4, round(4.4 * scale)), cv2.LINE_AA)
                cv2.polylines(rgba, [pts], False, (*SELECTION_BGR, 255), max(2, round(2.2 * scale)), cv2.LINE_AA)
            draw_numbered_vertices(rgba, pts, scale, fill=(*SELECTION_BGR, 255), outline=(14, 22, 28, 245))

        if has_flow:
            flow.draw_interactive(state, rgba)

        return True, rgba
