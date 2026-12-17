"""Rectangle geometry and local metric/pixel working views."""

import cv2
import numpy as np

from components.homography.geometry import homography_matrix, transform_points


def make_work_view(image, mask, size, image_to_plane, max_size, margin):
    ys, xs = np.nonzero(mask)
    bbox = np.array([[xs.min(), ys.min()], [xs.max(), ys.min()],
                     [xs.max(), ys.max()], [xs.min(), ys.max()]], dtype=float)
    mapping = np.eye(3)
    if image_to_plane is not None:
        invalid = "image_to_plane must be a finite invertible 3x3 matrix"
        mapping = homography_matrix(image_to_plane, message=invalid)
        magnitude = np.abs(mapping).max()
        if magnitude == 0:
            raise ValueError(invalid)
        mapping = mapping / magnitude
        if np.linalg.slogdet(mapping)[0] == 0:
            raise ValueError(invalid)
    divisors = bbox @ mapping[2, :2] + mapping[2, 2]
    if not ((divisors > 0).all() or (divisors < 0).all()):
        raise ValueError("Mask bounding box crosses the calibration horizon")
    plane_bbox = transform_points(bbox, mapping)
    center = transform_points([xs.mean(), ys.mean()], mapping)
    span = np.maximum(np.ptp(plane_bbox, axis=0), 1e-6)
    padding = margin * span.max()
    radius = np.linalg.norm(size) * (0.5 + margin)
    low = np.minimum(plane_bbox.min(axis=0) - padding, center - radius)
    high = np.maximum(plane_bbox.max(axis=0) + padding, center + radius)
    if image_to_plane is None:
        # Keep the full work margin at the frame edge for partially visible trays.
        native_scale = 1.0
    else:
        native_scale = np.sqrt(((np.ptp(xs) + 1) * (np.ptp(ys) + 1)) / np.prod(span))
    scale = min(native_scale, (max_size - 1) / max(high - low))
    if not np.isfinite(scale) or scale <= 0:
        raise ValueError("Invalid working scale; check calibration and dimensions")
    plane_to_work = np.array([[scale, 0, -low[0] * scale], [0, scale, -low[1] * scale], [0, 0, 1]])
    image_to_work = plane_to_work @ mapping
    work_size = tuple(np.clip(np.ceil((high - low) * scale).astype(int) + 1, 2, max_size))
    work_image = cv2.warpPerspective(image, image_to_work, work_size, flags=cv2.INTER_LINEAR)
    work_mask = cv2.warpPerspective(mask.astype(np.uint8), image_to_work, work_size,
                                    flags=cv2.INTER_NEAREST).astype(bool)
    if not work_mask.any():
        raise ValueError("The mask vanished in the calibrated working view")
    visible = cv2.warpPerspective(np.ones(mask.shape, np.uint8), image_to_work, work_size,
                                  flags=cv2.INTER_NEAREST)
    valid = cv2.erode(visible, np.ones((3, 3), np.uint8))
    return {"image": work_image, "mask": work_mask, "valid": valid, "visible": visible.astype(bool), "scale": scale,
            "size": np.asarray(size) * scale, "image_to_work": image_to_work,
            "work_to_image": np.linalg.inv(image_to_work), "work_to_plane": np.linalg.inv(plane_to_work)}


def replay_frame_score(mask, corners, image_shape):
    """Prefer visible tray coverage while penalizing mask outside the tray."""
    try:
        corners = np.asarray(corners, dtype=float)
    except (TypeError, ValueError):
        return None
    if getattr(mask, "shape", None) != image_shape or corners.shape != (4, 2) or not np.isfinite(corners).all():
        return None
    size = np.asarray(mask.shape[::-1])
    x0, y0 = np.clip(np.floor(corners.min(axis=0)), 0, size).astype(int)
    x1, y1 = np.clip(np.ceil(corners.max(axis=0)) + 1, 0, size).astype(int)
    if x0 >= x1 or y0 >= y1:
        return None
    region = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    points = np.rint((corners - (x0, y0)) * 16).astype(np.int32)
    try:
        cv2.fillConvexPoly(region, points, 1, shift=4)
    except cv2.error:
        return None
    inside = int(np.count_nonzero(region & (mask[y0:y1, x0:x1] != 0)))
    if not inside:
        return None
    tray_area = int(cv2.countNonZero(region))
    outside = int(np.count_nonzero(mask)) - inside
    return inside / (tray_area + outside), inside / tray_area
