"""Display values for already accepted terrain and its Qt card."""
import math

import numpy as np

from components.game_rules.scene import OBSTACLE_HEIGHT
from components.homography import transform_points
from components.homography.geometry import polygon_area
from .board import TERRAIN_KIND_BGR, bgr_hex


def terrain_row(state, item):
    tid = str(item.get("terrain_id") or "")
    kind = str(item.get("kind") or "blocking")
    label = str(item.get("label") or tid or "Terrain")
    height = item.get("height")
    is_obstacle = kind == "obstacle"
    height_text = f"{OBSTACLE_HEIGHT:g} (fixed)" if is_obstacle else (f"{height:g}" if isinstance(height, (int, float)) else "—")
    height_raw = f"{OBSTACLE_HEIGHT:g}" if is_obstacle else ("" if height is None else f"{height:g}")
    bgr = TERRAIN_KIND_BGR.get(kind, (162, 174, 184))

    frame_h, frame_w = state.current.frame.shape[:2]
    matrix = state.board.homography["matrix"] if state.board.homography is not None else None
    if item.get("polygon_source") is not None and matrix is not None:
        poly_img = transform_points(item["polygon_source"], matrix)
    elif item.get("polygon_image") is not None:
        poly_img = np.asarray(item["polygon_image"], dtype=float)
    else:
        poly_img = np.empty((0, 2), dtype=float)
    vertices = int(len(poly_img))
    if vertices >= 3 and np.isfinite(poly_img).all():
        center = poly_img.mean(axis=0)
        cx = float(np.clip(center[0] / max(1, frame_w), 0.02, 0.98))
        cy = float(np.clip(center[1] / max(1, frame_h), 0.02, 0.98))
    else:
        cx, cy = 0.5, 0.5

    area_text = f"{vertices} vertices"
    try:
        if item.get("polygon_source") is not None and state.board.source_to_plane is not None:
            pts_mm = transform_points(item["polygon_source"], state.board.source_to_plane)
        elif item.get("polygon_image") is not None and state.board.image_to_plane is not None:
            pts_mm = transform_points(item["polygon_image"], state.board.image_to_plane)
        else:
            pts_mm = None
        if pts_mm is not None and len(pts_mm) >= 3 and np.isfinite(pts_mm).all():
            area_mm2 = polygon_area(pts_mm)
            if area_mm2 > 0:
                area_in2 = area_mm2 / (25.4 * 25.4)
                area_text = f"{vertices} pts · {area_in2:.1f} sq in"
    except (TypeError, ValueError):
        pass

    return dict(
        id=tid,
        label=label,
        kind=kind,
        kindLabel=kind.title(),
        heightText=height_text,
        heightRaw=height_raw,
        color=bgr_hex(bgr),
        vertices=vertices,
        areaText=area_text,
        centerX=cx,
        centerY=cy,
    )


def place_terrain_card(cx, cy):
    card_x = cx - 0.16 if cx > 0.30 else cx + 0.16
    return (float(np.clip(card_x, 0.12, 0.88)), float(np.clip(cy, 0.14, 0.86)))


def parse_terrain(values, *, editing):
    label = str(values.get("label") or "").strip()
    if not label:
        raise ValueError("Enter a terrain label.")
    kind = str(values.get("kind") or "").strip() or "difficult"
    raw_height = values.get("height")
    height_text = "" if raw_height is None else str(raw_height).strip()
    height = OBSTACLE_HEIGHT if kind == "obstacle" else float(height_text) if height_text else None
    if height is not None and (not math.isfinite(height) or height < 0):
        message = ("Enter a finite, non-negative height, or leave unknown values empty." if editing else
                   "Enter finite, non-negative numbers, or leave unknown values empty.")
        raise ValueError(message)
    return dict(label=label, kind=kind, height=height)


class TerrainRows:
    def __init__(self):
        self._key = None
        self.rows = []

    def project(self, state):
        # A calibration fixes all three projection matrices for this generation.
        visible = state.stage == "register" and state.board.homography is not None
        key = (state.source_ref.generation, state.board.calibration_version,
               state.current.frame.shape[:2], state.rules.terrain) if visible else None
        if key != self._key:
            self.rows = [terrain_row(state, item) for item in state.rules.terrain] if visible else []
            self._key = key
        return self.rows
