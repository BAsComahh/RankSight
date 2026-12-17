"""Fixed-core pixel arbitration on native masks, independent of ledger lifetime."""
from dataclasses import dataclass, fields
from itertools import combinations

import cv2
import numpy as np

from . import defaults


@dataclass(frozen=True, slots=True)
class CorePolicy:
    donor_policy_version: int = defaults.EDGETAM_TRAY_CORE_DONOR_POLICY_VERSION
    donor_min_restored_pixels: int = defaults.EDGETAM_TRAY_CORE_DONOR_MIN_RESTORED_PIXELS
    donor_min_native_fraction: float = defaults.EDGETAM_TRAY_CORE_DONOR_MIN_NATIVE_FRACTION
    donor_min_core_fraction: float = defaults.EDGETAM_TRAY_CORE_DONOR_MIN_CORE_FRACTION
    min_gray_std: float = defaults.EDGETAM_TRAY_CORE_MIN_GRAY_STD
    min_correlation: float = defaults.EDGETAM_TRAY_CORE_MIN_CORRELATION
    residual_threshold: float = defaults.EDGETAM_TRAY_CORE_RESIDUAL_THRESHOLD
    max_changed_fraction: float = defaults.EDGETAM_TRAY_CORE_MAX_CHANGED_FRACTION
    challenger_min_coverage: float = defaults.EDGETAM_TRAY_CORE_CHALLENGER_MIN_COVERAGE
    relocation_max_coverage: float = defaults.EDGETAM_TRAY_CORE_RELOCATION_MAX_COVERAGE
    relocation_min_outside: float = defaults.EDGETAM_TRAY_CORE_RELOCATION_MIN_OUTSIDE

    @classmethod
    def from_settings(cls, settings):
        return cls(**{f.name: settings["EDGETAM_TRAY_CORE_" + f.name.upper()] for f in fields(cls)})


def _roi(bounds):
    x0, y0, x1, y1 = bounds
    return np.s_[y0:y1, x0:x1]


def _readonly(array):
    return np.frombuffer(array.tobytes(), dtype=array.dtype).reshape(array.shape)


def _luma(frame, roi, core):
    return cv2.cvtColor(frame[roi], cv2.COLOR_BGR2GRAY)[core]


def _matches(frame, reference, policy: CorePolicy):
    current = _luma(frame, reference.roi, reference.core).astype(float)
    if current.std() < policy.min_gray_std:
        return False
    correlation = np.corrcoef(current, reference.template)[0, 1]
    if not correlation >= policy.min_correlation:
        return False
    residual = current - reference.template
    changed = np.abs(residual - np.median(residual)) > policy.residual_threshold
    return changed.mean() <= policy.max_changed_fraction


def _relocated(mask, reference, policy: CorePolicy):
    covered = np.count_nonzero(mask[reference.roi] & reference.core)
    if covered >= policy.relocation_max_coverage * reference.area:
        return False
    outside = np.count_nonzero(mask) - np.count_nonzero(mask[_roi(reference.tray_bounds)])
    return outside >= policy.relocation_min_outside * reference.area


def _unique_cores(eligible):
    unique = {obj: ref.core.copy() for obj, ref in eligible.items()}
    overlapping = set()
    for a, b in combinations(eligible.values(), 2):
        x0, y0 = max(a.bounds[0], b.bounds[0]), max(a.bounds[1], b.bounds[1])
        x1, y1 = min(a.bounds[2], b.bounds[2]), min(a.bounds[3], b.bounds[3])
        if x0 >= x1 or y0 >= y1:
            continue
        ax, ay = a.bounds[:2]
        bx, by = b.bounds[:2]
        a_roi = _roi((x0 - ax, y0 - ay, x1 - ax, y1 - ay))
        b_roi = _roi((x0 - bx, y0 - by, x1 - bx, y1 - by))
        shared = a.core[a_roi] & b.core[b_roi]
        if shared.any():
            unique[a.object_id][a_roi] &= ~shared
            unique[b.object_id][b_roi] &= ~shared
            overlapping.add(frozenset((a.object_id, b.object_id)))
    return unique, overlapping


def apply_tray_core_guard(frame, object_ids, native_masks, references, positive_mask, *,
                          policy: CorePolicy = CorePolicy()):
    """Propose publication edits using only pre-edit mask evidence."""
    rows = {obj: row for row, obj in enumerate(object_ids)}
    eligible, retired = {}, set()
    for ref in references:
        obj = ref.object_id
        if obj not in rows or _relocated(native_masks[rows[obj]], ref, policy):
            retired.add(obj)
        elif _matches(frame, ref, policy):
            eligible[obj] = ref
    edits, touched = [], set()
    pairs, native_areas = [], {}
    transferred = blanked = 0
    unique, overlapping = _unique_cores(eligible)
    supported = {obj for obj, ref in eligible.items()
                 if np.count_nonzero(native_masks[rows[obj]][ref.roi] & unique[obj]) >=
                 policy.challenger_min_coverage * ref.area}
    for obj, ref in eligible.items():
        owner = rows[obj]
        roi = ref.roi
        claim = unique[obj] & ~native_masks[owner][roi]
        if not claim.any():
            continue
        positive = None
        for donor, row in rows.items():
            if donor == obj:
                continue
            challenged = claim & native_masks[row][roi]
            if not challenged.any():
                continue
            if positive is None:
                positive = positive_mask(obj, roi)
                if positive.shape != claim.shape or positive.dtype != np.bool_:
                    raise ValueError("EdgeTAM owner positivity does not match the tray ROI")
            restore = challenged & positive
            overlap = frozenset((donor, obj)) in overlapping
            can_blank = donor in supported and not overlap
            remove = challenged if can_blank else restore
            count = int(np.count_nonzero(remove))
            if count:
                edits.append((owner, row, roi, restore, remove))
                restored = int(np.count_nonzero(restore))
                if donor not in native_areas:
                    native_areas[donor] = int(np.count_nonzero(native_masks[row]))
                native_area = native_areas[donor]
                native_fraction = restored / native_area
                core_fraction = restored / ref.area
                if not restored:
                    reason = "blank_only"
                elif overlap:
                    reason = "overlapping_cores"
                elif donor not in supported:
                    reason = "no_independent_support"
                elif (restored < policy.donor_min_restored_pixels
                      or native_fraction < policy.donor_min_native_fraction
                      or core_fraction < policy.donor_min_core_fraction):
                    reason = "below_threshold"
                else:
                    reason = None
                pairs.append(dict(donor_id=donor, owner_id=obj, restored_pixels=restored,
                                  blanked_pixels=count - restored, donor_native_area=native_area,
                                  owner_core_area=ref.area, donor_has_independent_support=donor in supported,
                                  native_fraction=native_fraction, core_fraction=core_fraction,
                                  exclusion_reason=reason))
                transferred += restored
                blanked += count - restored
                touched.update((obj, donor))
    masks = native_masks
    if edits:
        masks = native_masks.copy()
        for owner, donor, roi, restore, remove in edits:
            masks[owner][roi][restore] = True
            masks[donor][roi][remove] = False
    return masks, {"touched_ids": sorted(touched), "retired_ids": sorted(retired),
                   "removal_pairs": pairs, "transferred_pixels": transferred, "blanked_pixels": blanked}
