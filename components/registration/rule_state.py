"""Manually supplied rule inputs including initial front marks, independent of SAM."""

from copy import deepcopy

import numpy as np

from components.homography import transform_points
from components.homography.geometry import homography_matrix


def inverse_projection(matrix):
    """Return a finite inverse or report an unusable calibration to the caller."""
    try:
        with np.errstate(over="ignore", invalid="ignore", divide="ignore"):
            inverse = np.linalg.inv(homography_matrix(matrix))
        if np.isfinite(inverse).all():
            return inverse
    except (TypeError, ValueError, OverflowError, np.linalg.LinAlgError):
        pass
    raise ValueError("Calibration projection is unusable.")


def edge_headings(corners):
    corners = np.asarray(corners, dtype=float)
    directions = (corners + np.roll(corners, -1, axis=0)) / 2 - corners.mean(axis=0)
    return np.degrees(np.arctan2(directions[:, 1], directions[:, 0]))


def retained_tray(prediction, tracking_map, object_id, unit_id, calibration_version, *, image_to_plane=None):
    """Use the last accepted tray when a currently tracked mask fails fitting."""
    if (prediction is None or object_id in prediction.get("unavailable_ids", ())
            or object_id in prediction.get("inactive_ids", ()) or object_id in prediction.get("trays", {})
            or object_id not in prediction.get("tray_errors", {})):
        return None
    if not any(obj == object_id and mask.any() for obj, mask in
               zip(prediction.get("object_ids", ()), prediction.get("masks", ()))):
        return None
    tracking = (tracking_map or {}).get(unit_id)
    if tracking is None or not tracking.active or tracking.status != "tracking" or tracking.recovery_update_error:
        return None
    last = tracking.last_accepted_position
    if not last or last.get("calibration_version") != calibration_version:
        return None
    try:
        corners = np.asarray(last.get("corners_mm"), dtype=float)
    except (TypeError, ValueError, OverflowError):
        return None
    if corners.shape != (4, 2) or not np.isfinite(corners).all():
        return None
    tray = {"corners_plane": corners.tolist(), "retained": True,
            "tray_source": "retained", "needs_review": last.get("needs_review")}
    for key in ("corners_source", "center_source"):
        value = last.get(key)
        tray[key] = np.asarray(value).tolist() if value is not None else None
    try:
        tray["corners_image"] = transform_points(corners, inverse_projection(image_to_plane)).tolist()
    except ValueError:
        return None
    return tray


def effective_tray(prediction, tracking_map, object_id, unit_id, calibration_version, *,
                   allow_retained=False, image_to_plane=None):
    tray = (prediction or {}).get("trays", {}).get(object_id)
    if tray is not None or not allow_retained:
        return tray, False
    tray = retained_tray(prediction, tracking_map, object_id, unit_id, calibration_version,
                         image_to_plane=image_to_plane)
    return tray, tray is not None


class RuleState:
    def __init__(self):
        self.fronts = {}
        self.terrain = []
        self.track_facing = False

    @staticmethod
    def _source_ray(front, corners, edge, source_to_plane):
        if source_to_plane is not None:
            centre = corners.mean(axis=0)
            midpoint = (corners[edge] + corners[(edge + 1) % 4]) / 2
            front["source_ray"] = transform_points([centre, midpoint], np.linalg.inv(source_to_plane)).tolist()

    @staticmethod
    def _angle(front, source_to_plane):
        if source_to_plane is not None and front.get("source_ray") is not None:
            ray = transform_points(front["source_ray"], source_to_plane)
            delta = ray[1] - ray[0]
            return float(np.degrees(np.arctan2(delta[1], delta[0])))
        return front["angle_deg"]

    def set_front(self, object_id, tray, point_mm, frame_index, *, source_to_plane=None):
        corners = np.asarray(tray["corners_plane"], dtype=float)
        starts, delta = corners, np.roll(corners, -1, axis=0) - corners
        t = np.clip(((np.asarray(point_mm) - starts) * delta).sum(axis=1) / (delta * delta).sum(axis=1), 0, 1)
        edge = int(np.argmin(np.linalg.norm(starts + t[:, None] * delta - point_mm, axis=1)))
        self.fronts[object_id] = {"angle_deg": float(edge_headings(corners)[edge]), "parity": edge % 2,
                                  "frame_index": frame_index, "source": "manual"}
        self._source_ray(self.fronts[object_id], corners, edge, source_to_plane)

    def scene(self, roster, prediction, image_to_plane, board_size_mm, metadata, *, source_to_plane=None,
              tracking=None, allow_retained=False, calibration_version=None):
        if image_to_plane is None or board_size_mm is None:
            raise ValueError("Confirm the table and its board dimensions.")
        inverse_projection(image_to_plane)
        if roster is None or prediction is None:
            raise ValueError("Register unit masks and bind their types first.")
        units, warnings, missing = [], [], []
        cal_ver = calibration_version if calibration_version is not None else (metadata or {}).get("calibration_version")
        inactive = set(prediction.get("inactive_ids", []))
        unavailable = set(prediction.get("unavailable_ids", [])) | (roster.bindings.keys() - set(prediction["object_ids"]))
        for object_id in unavailable - inactive:
            missing.append(int(object_id))
            warnings.append(f"{roster.bindings[object_id]} has no accepted tracking position; the registered scene is incomplete.")
        for object_id in prediction["object_ids"]:
            if object_id in unavailable or object_id in inactive:
                continue
            unit_id = roster.bindings.get(object_id)
            tray, is_retained = effective_tray(prediction, tracking, object_id, unit_id, cal_ver,
                                              allow_retained=allow_retained and unit_id is not None,
                                              image_to_plane=image_to_plane)
            if unit_id is None or tray is None:
                missing.append(int(object_id))
                warnings.append(f"Mask {object_id} has no labelled tray; the registered scene is incomplete.")
                continue
            if is_retained:
                warnings.append(f"{unit_id}: using occluded (retained) tray position.")
            unit = roster.units[unit_id]
            profile = {**roster.types[unit["type_id"]].get("attributes", {}), **unit["attributes"]}
            corners = (transform_points(tray["corners_source"], source_to_plane).tolist()
                       if source_to_plane is not None and tray.get("corners_source") is not None else tray["corners_plane"])
            front = self.fronts.get(object_id)
            if not self.track_facing and (metadata is None or front is not None and front.get("frame_index") != metadata.get("frame_index")):
                front = None
            edge = None
            if front is not None:
                angles = edge_headings(corners)
                options = range(4) if front["parity"] is None else [front["parity"], front["parity"] + 2]
                reference = self._angle(front, source_to_plane)
                edge = min(options, key=lambda i: abs((angles[i] - reference + 180) % 360 - 180))
                if front["source"] == "dvmnet_rectangle_edge":
                    warnings.append(f"{unit_id}: facing estimated by appearance selection of a tray edge (experimental).")
                elif front["source"] != "manual":
                    warnings.append(f"{unit_id}: facing estimated from rectangle continuity; 180-degree turns are ambiguous.")
                    lengths = np.linalg.norm(np.roll(np.asarray(corners), -1, axis=0) - corners, axis=1)
                    if np.isclose(lengths[0], lengths[1], rtol=.01):
                        warnings.append(f"{unit_id}: a square base also has 90-degree facing ambiguity.")
                phase = front.get("appearance", {}).get("recovery_phase")
                if phase in ("pending", "failed"):
                    warnings.append(f"{unit_id}: facing recovery {phase}; using the previous Estimated front.")
            units.append({"unit_id": unit_id, "object_id": int(object_id), "corners_mm": corners,
                          "tray_source": tray.get("tray_source"), "needs_review": tray.get("needs_review"),
                          "front_edge": edge, "height": profile.get("height"), "speed_in": profile.get("speed_in"),
                          "side": profile.get("side"), "unit_kind": profile.get("unit_kind"),
                          "special_rules": deepcopy(profile.get("special_rules", [])),
                          "state": {"engaged": profile.get("engaged"), "wavering": profile.get("wavering")},
                          "facing_source": front["source"] if front else None})
        terrain = [{**item, "polygon_mm": (transform_points(item["polygon_source"], source_to_plane).tolist()
                                          if source_to_plane is not None and item.get("polygon_source") is not None else
                                          transform_points(item["polygon_image"], image_to_plane).tolist())}
                   for item in self.terrain]
        return {"ruleset": "kow4-mini", "board_size_mm": list(board_size_mm), "units": units, "terrain": terrain,
                "warnings": warnings, "geometry_complete": not missing, "missing_object_ids": missing, "snapshot": deepcopy(metadata)}

    def snapshot(self):
        return {"ruleset": "kow4-mini", "fronts": deepcopy(self.fronts), "terrain": deepcopy(self.terrain),
                "facing_tracking_enabled": self.track_facing,
                "facing_assumption": ("Rectangle continuity assumes associated axes and small inter-observation turns; square bases add ambiguity."
                                      if self.track_facing else "Directed facing tracking disabled; initial registration evidence only.")}
