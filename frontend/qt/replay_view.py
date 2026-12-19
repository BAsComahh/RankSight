"""Render the selected replay scene without touching live playback state."""
from collections.abc import Mapping
import math

import cv2
import numpy as np

from components.homography import transform_points
from .board import (
    SELECTION_BGR, SIDE_A_BGR, SIDE_B_BGR,
    badge_dict, draw_dashed_poly, draw_corner_brackets,
    draw_badge_leader, place_badges, unit_badge_label, unit_list_side,
)


def _finite_corners(corners):
    try:
        arr = np.asarray(corners, dtype=float)
    except (TypeError, ValueError):
        return None
    return arr if arr.shape == (4, 2) and np.isfinite(arr).all() else None


def replay_unit_corners(unit):
    if unit.get("active", True) and unit.get("position_status") == "available":
        return _finite_corners(unit.get("corners_mm"))
    return None


def _step_pose_corners_mm(event, scene, endpoint):
    if not isinstance(event, Mapping):
        return None
    pose = event.get(endpoint)
    end = event.get("end")
    if not isinstance(pose, Mapping) or not isinstance(end, Mapping):
        return None
    board = scene.get("calibration", {}).get("board", {})
    matrix = board.get("source_to_plane")
    corners = None
    compatible = (
        matrix is not None
        and pose.get("corners_source") is not None
        and list(pose.get("source_image_size") or ()) == list(end.get("source_image_size") or ())
        and pose.get("source", {}).get("video") == end.get("source", {}).get("video")
    )
    if compatible:
        try:
            corners = transform_points(np.asarray(pose["corners_source"], dtype=float), np.asarray(matrix, dtype=float))
        except (TypeError, ValueError):
            corners = None
    if corners is None:
        corners = pose.get("corners_mm")
    return _finite_corners(corners)


def _draw_rotation_cue(canvas, start_poly, end_poly, rot_deg, scale):
    center = end_poly.mean(axis=0)
    cx, cy = int(round(center[0])), int(round(center[1]))
    edges = np.roll(start_poly, -1, axis=0)[:2] - start_poly[:2]
    lengths = np.linalg.norm(edges, axis=1)
    edge = edges[int(np.argmax(lengths))]
    theta0 = math.degrees(math.atan2(edge[1], edge[0]))
    sweep = float(rot_deg) if isinstance(rot_deg, (int, float)) and math.isfinite(rot_deg) else 0.0
    diag = float(np.linalg.norm(end_poly[2] - end_poly[0]))
    radius = max(round(38 * scale), min(round(68 * scale), int(round(diag * 0.75))))

    # Radial reference spokes from center along start & end axis
    r_inner = max(round(12 * scale), int(round(diag * 0.30)))
    for ang, col, thick in ((theta0, (245, 232, 200), max(1, round(1.4 * scale))),
                            (theta0 + sweep, SELECTION_BGR, max(2, round(2.0 * scale)))):
        rad = math.radians(ang)
        p0 = (int(round(cx + r_inner * math.cos(rad))), int(round(cy + r_inner * math.sin(rad))))
        p1 = (int(round(cx + (radius + round(8 * scale)) * math.cos(rad))),
              int(round(cy + (radius + round(8 * scale)) * math.sin(rad))))
        cv2.line(canvas, p0, p1, (26, 20, 12), thick + 2, cv2.LINE_AA)
        cv2.line(canvas, p0, p1, col, thick, cv2.LINE_AA)

    if abs(sweep) >= 1.0:
        start_a, end_a = (theta0, theta0 + sweep) if sweep > 0 else (theta0 + sweep, theta0)
        cv2.ellipse(canvas, (cx, cy), (radius, radius), 0, start_a, end_a, (26, 20, 12), max(4, round(4.4 * scale)), cv2.LINE_AA)
        cv2.ellipse(canvas, (cx, cy), (radius, radius), 0, start_a, end_a, SELECTION_BGR, max(2, round(2.4 * scale)), cv2.LINE_AA)
        tip_rad = math.radians(theta0 + sweep)
        tang = tip_rad + (math.pi / 2 if sweep > 0 else -math.pi / 2)
        tx, ty = cx + radius * math.cos(tip_rad), cy + radius * math.sin(tip_rad)
        tail = (int(round(tx - 12 * scale * math.cos(tang))), int(round(ty - 12 * scale * math.sin(tang))))
        head = (int(round(tx + 3 * scale * math.cos(tang))), int(round(ty + 3 * scale * math.sin(tang))))
        cv2.arrowedLine(canvas, tail, head, (26, 20, 12), max(4, round(4.4 * scale)), cv2.LINE_AA, tipLength=0.65)
        cv2.arrowedLine(canvas, tail, head, SELECTION_BGR, max(2, round(2.4 * scale)), cv2.LINE_AA, tipLength=0.65)
    return radius


def _replay_board(state, replay, preview_size, *, trays=True, labels=True):
    width = max(320, int(preview_size[0]))
    height = max(220, int(preview_size[1]))
    panel = np.full((height, width, 3), (19, 14, 9), dtype=np.uint8)
    scene = replay.scene
    if scene is None:
        return panel, []

    dimensions = np.asarray(scene["board_size_mm"], dtype=float)
    margin_x, margin_y = 14, 14
    scale = min((width - margin_x * 2) / dimensions[0], (height - margin_y * 2) / dimensions[1])
    board_w, board_h = np.maximum(1, np.rint(dimensions * scale).astype(int))
    origin_x = (width - board_w) // 2
    origin_y = (height - board_h) // 2

    board = None
    background = scene.get("background")
    if background is not None:
        try:
            matrix = np.asarray(scene["calibration"]["board"]["image_to_plane"], dtype=float)
            if matrix.shape != (3, 3) or not np.isfinite(matrix).all():
                raise ValueError("Invalid image calibration")
            board = cv2.warpPerspective(
                background,
                np.diag([scale, scale, 1.0]) @ matrix,
                (int(board_w), int(board_h)),
            )
        except (KeyError, TypeError, ValueError, cv2.error):
            board = None
    if board is None:
        board = np.full((int(board_h), int(board_w), 3), (38, 32, 26), dtype=np.uint8)
        step_px = max(24, int(round(150.0 * scale)))
        for gx in range(step_px, int(board_w), step_px):
            cv2.line(board, (gx, 0), (gx, int(board_h)), (52, 44, 36), 1)
        for gy in range(step_px, int(board_h), step_px):
            cv2.line(board, (0, gy), (int(board_w), gy), (52, 44, 36), 1)

    step = scene["step"]
    highlight = step["unit_id"]
    event = step.get("event")
    draw_scale = max(1.0, height / 720.0)
    valid = []
    for unit_id, unit in scene["units"].items():
        points = replay_unit_corners(unit)
        if points is not None:
            side = unit_list_side(state, unit_id, missing="A")
            front_edge = unit.get("front_edge")
            valid.append((unit_id, side, front_edge, np.rint(points * scale).astype(np.int32)))

    occ = np.zeros((height, width), np.uint8)
    end_active_poly = None
    if trays:
        overlay = board.copy()
        # Translucent 13% tray fill so miniatures underneath remain crisp and visible
        for unit_id, side, _, polygon in valid:
            is_active = unit_id == highlight
            fill_bgr = SELECTION_BGR if is_active else (SIDE_A_BGR[0] if side == "A" else SIDE_B_BGR[0])
            cv2.fillPoly(overlay, [polygon], fill_bgr)
        cv2.addWeighted(overlay, 0.13, board, 0.87, 0, board)

        # Extra subtle tint for the highlighted step unit
        for unit_id, _, _, polygon in valid:
            if unit_id == highlight:
                hi = board.copy()
                cv2.fillPoly(hi, [polygon], SELECTION_BGR)
                cv2.addWeighted(hi, 0.10, board, 0.90, 0, board)
                break

    for unit_id, side, front_edge, polygon in valid:
        is_active = unit_id == highlight
        panel_poly = polygon + np.array([origin_x, origin_y], dtype=np.int32)
        cv2.fillPoly(occ, [panel_poly], 1)
        if not trays:
            continue
        stroke_bgr = SELECTION_BGR if is_active else (SIDE_A_BGR[0] if side == "A" else SIDE_B_BGR[0])
        if is_active:
            end_active_poly = polygon.astype(float)
            cv2.polylines(board, [polygon], True, (26, 20, 12), max(4, round(4.8 * draw_scale)), cv2.LINE_AA)
            cv2.polylines(board, [polygon], True, stroke_bgr, max(2, round(2.6 * draw_scale)), cv2.LINE_AA)
            bx0, by0 = int(polygon[:, 0].min()), int(polygon[:, 1].min())
            bx1, by1 = int(polygon[:, 0].max()), int(polygon[:, 1].max())
            pad = max(3, round(4 * draw_scale))
            draw_corner_brackets(
                board,
                max(2, bx0 - pad), max(2, by0 - pad),
                min(int(board_w) - 3, bx1 + pad), min(int(board_h) - 3, by1 + pad),
                (255, 255, 255), max(2, round(2.2 * draw_scale)), round(12 * draw_scale),
            )
        else:
            cv2.polylines(board, [polygon], True, (26, 20, 12), max(3, round(3.4 * draw_scale)), cv2.LINE_AA)
            cv2.polylines(board, [polygon], True, stroke_bgr, max(1, round(1.8 * draw_scale)), cv2.LINE_AA)
        if isinstance(front_edge, int) and 0 <= front_edge < 4:
            p0 = tuple(polygon[front_edge])
            p1 = tuple(polygon[(front_edge + 1) % 4])
            cv2.line(board, p0, p1, (255, 255, 255), max(2, round(2.4 * draw_scale)), cv2.LINE_AA)

    # Render start ghost + motion trajectory / rotation arc for Move & Rotate steps
    start_corners_mm = _step_pose_corners_mm(event, scene, "start") if trays else None
    if trays and event is not None and start_corners_mm is not None and end_active_poly is not None:
        if event.get("replay_frame") is not None:
            # The screenshot supplies the visible tray outline, while the
            # motion cue continues to point to the confirmed event pose.
            end_corners_mm = _step_pose_corners_mm(event, scene, "end")
            if end_corners_mm is not None:
                end_active_poly = np.rint(end_corners_mm * scale)
        start_poly = start_corners_mm * scale
        start_int = np.rint(start_poly).astype(np.int32)
        cv2.fillPoly(occ, [start_int + np.array([origin_x, origin_y], dtype=np.int32)], 1)
        draw_dashed_poly(board, start_poly, (245, 232, 200), thickness=max(1, round(1.6 * draw_scale)))
        if event.get("kind") == "translation":
            sc = start_poly.mean(axis=0)
            ec = end_active_poly.mean(axis=0)
            sc_i = (int(round(sc[0])), int(round(sc[1])))
            ec_i = (int(round(ec[0])), int(round(ec[1])))
            cv2.circle(board, sc_i, max(4, round(4.5 * draw_scale)), (26, 20, 12), -1, cv2.LINE_AA)
            cv2.circle(board, sc_i, max(3, round(3.2 * draw_scale)), (245, 232, 200), 2, cv2.LINE_AA)
            dist_px = float(np.hypot(ec[0] - sc[0], ec[1] - sc[1]))
            if dist_px > 6.0:
                tip = max(0.14, min(0.32, 14.0 * draw_scale / dist_px))
                cv2.arrowedLine(board, sc_i, ec_i, (26, 20, 12), max(4, round(4.5 * draw_scale)), cv2.LINE_AA, tipLength=tip)
                cv2.arrowedLine(board, sc_i, ec_i, SELECTION_BGR, max(2, round(2.4 * draw_scale)), cv2.LINE_AA, tipLength=tip)
                cv2.line(occ, (sc_i[0] + origin_x, sc_i[1] + origin_y), (ec_i[0] + origin_x, ec_i[1] + origin_y), 1, max(8, round(10 * draw_scale)))
        elif event.get("kind") == "rotation":
            arc_r = _draw_rotation_cue(board, start_poly, end_active_poly, event.get("rotation_deg_estimate"), draw_scale)
            ec = end_active_poly.mean(axis=0)
            cv2.circle(occ, (int(round(ec[0])) + origin_x, int(round(ec[1])) + origin_y), int(arc_r * 0.8), 1, -1)

    cv2.rectangle(board, (0, 0), (int(board_w) - 1, int(board_h) - 1), (96, 78, 62), 1)
    panel[origin_y:origin_y + int(board_h), origin_x:origin_x + int(board_w)] = board

    if not labels:
        return panel, []

    # Place non-overlapping capsule labels using the shared integral occupancy solver
    entries = []
    for idx, (unit_id, side, _, polygon) in enumerate(valid):
        is_active = unit_id == highlight
        px0 = max(0, int(polygon[:, 0].min()) + origin_x)
        py0 = max(0, int(polygon[:, 1].min()) + origin_y)
        px1 = min(width, int(polygon[:, 0].max()) + 1 + origin_x)
        py1 = min(height, int(polygon[:, 1].max()) + 1 + origin_y)
        unit_box = (px0, py0, px1, py1)
        area = max(1, (px1 - px0) * (py1 - py0))
        dot = SIDE_A_BGR[0] if side == "A" else SIDE_B_BGR[0]
        border_bgr = SELECTION_BGR if is_active else dot
        entries.append((area, unit_box, unit_id, dot, border_bgr, idx, is_active))

    placed = place_badges(entries, occ, width, height, draw_scale)
    badges = []
    for box, entry, dist in placed:
        _, unit_box, label, dot, border_bgr, idx, is_active = entry
        unit_id = valid[idx][0]
        draw_badge_leader(panel, box, unit_box, dist, border_bgr, draw_scale, replay=True)
        badges.append(badge_dict(
            box, width, height, label, dot, border_bgr,
            kind="unit", unit_id=unit_id, name=unit_badge_label(state, unit_id), active=is_active,
        ))
    return panel, badges


def step_summary_text(step):
    if step is None:
        return ""
    event = step.get("event")
    if event is None:
        return "Baseline snapshot"
    if event.get("kind") == "translation":
        disp = event.get("net_displacement_mm")
        if isinstance(disp, (int, float)) and math.isfinite(disp):
            summary = f"{disp / 25.4:.2f} in · {disp:.1f} mm"
            deg = event.get("rotation_deg_estimate")
            if isinstance(deg, (int, float)) and math.isfinite(deg) and abs(deg) >= 10.0:
                summary += f" · {deg:+.1f}°"
            return summary
    elif event.get("kind") == "rotation":
        deg = event.get("rotation_deg_estimate")
        if isinstance(deg, (int, float)) and math.isfinite(deg):
            return f"{deg:+.1f}°"
    return ""


def _timeline(state, replay):
    timeline = []
    for idx, entry in enumerate(replay.steps):
        u_id = entry.get("unit_id") or ""
        u_side = unit_list_side(state, u_id, default="")
        timeline.append(dict(
            index=idx,
            label=entry["label"],
            unit=u_id,
            side=u_side,
            time=f"{entry['end_timestamp_seconds']:.1f}s",
            summary=step_summary_text(entry),
        ))
    return timeline


def _replay_info(state, replay):
    scene = replay.scene
    step = replay.steps[replay.selected] if replay.steps else None
    unavailable = []
    observed_time = recorded_time = calib_ver = dimensions = bg_note = "—"
    if scene is not None and scene["step"] == step:
        obs = scene["display_observation"]
        stamp = lambda value: "unknown" if value is None else f"{value:.2f}s"
        observed_time = stamp(obs.get("observation_timestamp_seconds"))
        recorded_time = stamp(obs.get("timestamp_seconds"))
        calib_ver = f"v{scene['calibration']['version']}"
        dims = scene["board_size_mm"]
        dimensions = f"{dims[0]:g} × {dims[1]:g} mm"
        bg_note = scene.get("background_note", "")
        for uid, unit in scene["units"].items():
            if replay_unit_corners(unit) is None:
                reason = "inactive" if not unit.get("active", True) else "unavailable"
                unavailable.append(f"{uid} ({reason})")
    else:
        dimensions = ""
        bg_note = "Loading step…" if step is not None and replay.loading and not replay.error else ""

    step_unit = (step.get("unit_id") or "") if step else ""
    step_side = unit_list_side(state, step_unit, default="")
    step_summary = step_summary_text(step)

    return dict(
        stepText=(f"Step {replay.selected} / {len(replay.steps) - 1}" if replay.steps
                  else "Loading history…" if replay.loading else "No steps"),
        stepLabel=step["label"] if step else "",
        stepUnit=step_unit,
        stepSide=step_side,
        stepSummary=step_summary,
        endTime=f"{step['end_timestamp_seconds']:.2f}s" if step else "—",
        firstTime=f"{replay.steps[0]['end_timestamp_seconds']:.1f}s" if replay.steps else "—",
        lastTime=f"{replay.steps[-1]['end_timestamp_seconds']:.1f}s" if replay.steps else "—",
        observedTime=observed_time,
        recordedTime=recorded_time,
        calibrationVersion=calib_ver,
        unavailable=", ".join(unavailable),
        unavailableCount=len(unavailable),
        backgroundNote=bg_note,
        boardDimensions=dimensions,
        error=replay.error or "",
    )


class ReplayView:
    def __init__(self):
        self.image_key = self._image = None
        self.badges = []
        self._timeline_key = self._info_key = None
        self._steps, self._info = [], {}

    def project(self, state, replay):
        timeline_key = (replay.epoch, replay.steps, tuple(
            (uid, unit_list_side(state, uid, default="")) for uid in state.units.units
        )) if replay.active else None
        if timeline_key != self._timeline_key:
            self._steps = _timeline(state, replay) if replay.active else []
            self._timeline_key = timeline_key
        info_key = (timeline_key, replay.selected, replay.scene_revision,
                    replay.loading, replay.error) if replay.active else None
        if info_key != self._info_key:
            self._info = _replay_info(state, replay) if replay.active else {}
            self._info_key = info_key
        return self._steps, self._info

    def render(self, state, replay, frame, *, show_trays, show_labels):
        height, width = frame.shape[:2]
        scene = replay.scene
        key = (
            replay.epoch, replay.scene_revision, width, height, show_trays, show_labels,
            tuple((uid, unit_list_side(state, uid),
                   unit_badge_label(state, uid) if show_labels else "")
                  for uid in scene["units"]) if scene is not None else (),
        )
        if key != self.image_key:
            self._image, self.badges = _replay_board(
                state, replay, (width, height), trays=show_trays, labels=show_labels,
            )
            self.image_key = key
        return self._image
