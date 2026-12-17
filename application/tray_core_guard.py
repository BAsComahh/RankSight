"""Fixed photo cores for ordinary Live EdgeTAM mask publication."""
from dataclasses import dataclass, replace
from math import isfinite

import cv2
import numpy as np

from components.tracking.tray_core_guard import (
    CorePolicy, _luma, _matches, _readonly, _relocated, _roi,
)
from . import config


@dataclass(frozen=True)
class TrayCoreReference:
    object_id: int
    tray_bounds: tuple
    corners: tuple
    bounds: tuple
    core: np.ndarray
    template: np.ndarray
    frame_index: int
    source_time: float

    @property
    def roi(self):
        return _roi(self.bounds)

    @property
    def area(self):
        return self.template.size


def _make_reference(obj, frame, masks, row, corners, frame_index, source_time):
    size = np.asarray(frame.shape[1::-1])
    x0, y0 = np.clip(np.floor(corners.min(axis=0)), 0, size).astype(int)
    x1, y1 = np.clip(np.ceil(corners.max(axis=0)) + 1, 0, size).astype(int)
    if x0 >= x1 or y0 >= y1:
        return None
    tray_bounds = (x0, y0, x1, y1)
    roi = _roi(tray_bounds)
    tray = np.zeros((y1 - y0, x1 - x0), dtype=np.uint8)
    points = np.rint(corners - (x0, y0)).astype(np.int32)
    cv2.fillConvexPoly(tray, points, 1)
    core = tray.astype(bool) & masks[row][roi]
    for other, mask in enumerate(masks):
        if other != row:
            core &= ~mask[roi]
    inset = config.EDGETAM_TRAY_CORE_INSET_PX
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (2 * inset + 1, 2 * inset + 1))
    core = cv2.erode(core.astype(np.uint8), kernel, borderType=cv2.BORDER_CONSTANT, borderValue=0)
    left, top, width, height = cv2.boundingRect(core)
    if not width or not height:
        return None
    bounds = (x0 + left, y0 + top, x0 + left + width, y0 + top + height)
    core = core[top:top + height, left:left + width].astype(bool)
    template = _luma(frame, _roi(bounds), core)
    if template.std() < config.EDGETAM_TRAY_CORE_MIN_GRAY_STD:
        return None
    return TrayCoreReference(obj, tray_bounds, tuple(map(tuple, corners)), bounds, _readonly(core),
                             _readonly(template), frame_index, source_time)


class TrayCoreLedger:
    """Owner-thread references scoped to one generation and rectified pixel grid."""
    def __init__(self, policy: CorePolicy | None = None):
        self.policy = policy or CorePolicy.from_settings(vars(config))
        self.clear()

    def clear(self):
        self.scope = None
        self.references = {}
        self.last_intervention = {}
        self.last_observation = None

    def invalidate(self, object_ids):
        for obj in object_ids:
            self.references.pop(obj, None)

    def _rewound(self, scope, frame_index, source_time):
        if scope != self.scope or self.last_observation is None:
            return False
        old_frame, old_time = self.last_observation
        return (frame_index < old_frame or source_time < old_time
                or (frame_index == old_frame) != (source_time == old_time))

    @staticmethod
    def _live(ref, frame_index, source_time):
        return (frame_index >= ref.frame_index and
                0 <= source_time - ref.source_time <= config.EDGETAM_TRAY_CORE_EXPIRY_SECONDS)

    def snapshot(self, scope, frame_index, source_time, active_ids):
        if (scope != self.scope or not isfinite(source_time) or self._rewound(scope, frame_index, source_time)
                or self.last_observation == (frame_index, source_time)):
            return ()
        return tuple(ref for obj, ref in self.references.items()
                     if obj in active_ids and frame_index > ref.frame_index and source_time > ref.source_time
                     and self._live(ref, frame_index, source_time))

    def accept_propagation(self, scope, frame_index, source_time, active_ids, diagnostics, *, preserved_ids=()):
        if not isfinite(source_time) or self._rewound(scope, frame_index, source_time):
            return
        if scope != self.scope:
            self.clear()
            self.scope = scope
        retired = set(diagnostics.get("retired_ids", ()))
        preserved = set(preserved_ids)
        self.references = {obj: ref for obj, ref in self.references.items()
                           if obj in preserved or (obj in active_ids and obj not in retired
                                                   and self._live(ref, frame_index, source_time))}
        for obj in set(diagnostics.get("touched_ids", ())) - preserved:
            self.last_intervention[obj] = max(frame_index, self.last_intervention.get(obj, -1))
        self.last_observation = frame_index, source_time

    def accept_geometry(self, scope, frame_index, source_time, frame, object_ids, masks, trays, healthy_ids, *,
                        touched_ids=()):
        if not isfinite(source_time) or self._rewound(scope, frame_index, source_time):
            return
        same_scope = scope == self.scope
        refs = dict(self.references) if same_scope else {}
        dirty = self.last_intervention if same_scope else {}
        for row, obj in enumerate(object_ids):
            ref = refs.get(obj)
            if obj not in healthy_ids:
                # Accepted propagation owns retirement. A temporary loss cannot
                # refresh a reference, but does not discard its remaining lease.
                continue
            if ref is not None and (frame_index <= ref.frame_index or source_time <= ref.source_time):
                continue
            if obj in touched_ids:
                continue
            if ref is not None and (not self._live(ref, frame_index, source_time) or _relocated(masks[row], ref, self.policy)):
                refs.pop(obj)
                ref = None
            tray = trays.get(obj, {})
            fit = tray.get("fit_sample") or {}
            fit_frame = fit.get("frame_index")
            fit_time = fit.get("timestamp_seconds")
            if (tray.get("method") != "stable_reuse" or tray.get("observation_frame_index") != frame_index
                    or fit_frame is None or not dirty.get(obj, -1) < fit_frame < frame_index
                    or (fit_time is not None and not fit_time < source_time)):
                continue
            corners = np.asarray(tray["corners_image"], dtype=float)
            if corners.shape != (4, 2) or not np.isfinite(corners).all():
                continue
            if ref is None:
                reference = _make_reference(obj, frame, masks, row, corners, frame_index, source_time)
                if reference is not None:
                    refs[obj] = reference
            elif tuple(map(tuple, corners)) == ref.corners and _matches(frame, ref, self.policy):
                refs[obj] = replace(ref, frame_index=frame_index, source_time=source_time)
        self.scope, self.references, self.last_intervention = scope, refs, dirty
        self.last_observation = frame_index, source_time
