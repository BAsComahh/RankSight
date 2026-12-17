"""Effective match behavior shared by Live, offline runs and portable manifests."""
from dataclasses import asdict, dataclass, fields
from itertools import accumulate
from math import isfinite
from pathlib import Path

from components.boundary_detection.tray.temporal import TrayStability
from components.motion_history import MotionRecorder
from components.tracking.edgetam import _MODEL_ID, validate_memory_gate_mode
from components.tracking.recovery import validate_overlap_limit
from components.tracking.tray_core_guard import CorePolicy
from components.tracking.status import validate_disappearance_seconds

from . import config
from .recovery_policy import validate_policy
from .static_unit_gate import validate_static_reuse_neighbor_mode


@dataclass(frozen=True, slots=True)
class MotionSettings:
    position_tolerance_mm: float
    rotation_tolerance_deg: float
    settle_seconds: float
    position_settle_mm: float
    rotation_settle_deg: float
    max_settle_gap_seconds: float
    min_settle_samples: int
    settle_policy: str | None = None  # Pre-policy v1 archives omit this key.

    def __post_init__(self):
        if any(type(getattr(self, field.name)) not in (float, int) for field in fields(self)
               if field.name != "settle_policy"):
            raise ValueError("Motion settings require scalar numbers")
        MotionRecorder(**asdict(self))


# Fixed build settings used directly by the tracking and geometry components.
# Snapshot these too, so portable comparisons do not depend on today's defaults.
_V1_FIXED = (
    "CL06_MIN_AREA_RATIO", "CL06_MAX_AREA_RATIO", "D05_RECOVERY_CONSECUTIVE_OBSERVATIONS",
    "EDGETAM_TRAY_CORE_INSET_PX", "EDGETAM_TRAY_CORE_EXPIRY_SECONDS", "EDGETAM_TRAY_CORE_MIN_GRAY_STD",
    "EDGETAM_TRAY_CORE_MIN_CORRELATION", "EDGETAM_TRAY_CORE_RESIDUAL_THRESHOLD",
    "EDGETAM_TRAY_CORE_MAX_CHANGED_FRACTION", "EDGETAM_TRAY_CORE_CHALLENGER_MIN_COVERAGE",
    "EDGETAM_TRAY_CORE_RELOCATION_MAX_COVERAGE", "EDGETAM_TRAY_CORE_RELOCATION_MIN_OUTSIDE",
    "AUTO_RECOVERY_ENABLED", "AUTO_RECOVERY_SIMILARITY", "AUTO_RECOVERY_MARGIN",
    "AUTO_RECOVERY_MIN_AREA_RATIO", "AUTO_RECOVERY_MAX_AREA_RATIO", "AUTO_RECOVERY_PROMPT",
    "AUTO_RECOVERY_DETECTION_THRESHOLD", "RECOVERY_OVERLAP_REJECT_RATIO",
)

_DONOR_SETTINGS = (
    "EDGETAM_TRAY_CORE_DONOR_POLICY_VERSION", "EDGETAM_TRAY_CORE_DONOR_MIN_RESTORED_PIXELS",
    "EDGETAM_TRAY_CORE_DONOR_MIN_NATIVE_FRACTION", "EDGETAM_TRAY_CORE_DONOR_MIN_CORE_FRACTION",
)
_FIXED = _V1_FIXED + _DONOR_SETTINGS


@dataclass(frozen=True, kw_only=True, slots=True)
class RunSpec:
    version: int
    mode: str
    tracker: str
    tracker_model: str | None
    model_id: str | None
    inference_fps: float | None
    disappearance_seconds: float
    tray_search: str
    tray_core_guard: bool
    tray_core_donor_memory_skip: bool = False
    static_reuse_policy_version: int
    static_unit_reuse: bool
    static_reuse_heartbeat_interval: int
    static_reuse_neighbor_mode: str
    static_reuse_neighbor_margin_px: int
    static_reuse_min_gray_std: float
    static_reuse_min_correlation: float
    static_reuse_residual_threshold: float
    static_reuse_max_changed_fraction: float
    memory_gate_mode: str
    memory_gate_min_area_ratio: float
    memory_gate_max_area_ratio: float
    auto_recovery_overlap: float
    auto_recovery_retry_delays: tuple[float, ...]
    review_candidate_ttl: float | None
    dormant_stop_propagation: bool
    motion: MotionSettings
    tray_stability: TrayStability
    fixed: tuple[tuple[str, bool | int | float | str], ...]

    @property
    def core_policy(self):
        return CorePolicy.from_settings(dict(self.fixed))

    def donor_fields(self):
        if self.version == 1:
            return {}
        fixed = dict(self.fixed)
        policy = {key.removeprefix("EDGETAM_TRAY_CORE_DONOR_").lower(): fixed[key] for key in _DONOR_SETTINGS}
        policy["min_own_coverage"] = fixed["EDGETAM_TRAY_CORE_CHALLENGER_MIN_COVERAGE"]
        return {"tray_core_donor_memory_skip": self.tray_core_donor_memory_skip,
                "tray_core_donor_policy": policy}

    @property
    def static_reuse_predicate(self):
        return dict(min_gray_std=self.static_reuse_min_gray_std, min_correlation=self.static_reuse_min_correlation,
                    residual_threshold=self.static_reuse_residual_threshold,
                    max_changed_fraction=self.static_reuse_max_changed_fraction)

    @property
    def recovery_policy(self):
        delays = self.auto_recovery_retry_delays
        if not delays and self.review_candidate_ttl is None:
            return None
        return dict(retry_delays_seconds=list(delays), retry_offsets_seconds=list(accumulate(delays)),
                    review_candidate_ttl_seconds=self.review_candidate_ttl, dormant_blocks_d05=bool(delays),
                    clock="accepted_main_source_time", dormant_stop_propagation=self.dormant_stop_propagation)

    def validate_build_settings(self):
        """Archived specs can be compared portably. Running one requires matching component constants."""
        if self.version != 2:
            raise ValueError("Legacy RunSpec is for archive comparison only")
        if self.motion.settle_policy != config.MOTION_PARAMETERS["settle_policy"]:
            raise ValueError("RunSpec motion.settle_policy differs from this tracking build")
        if (self.memory_gate_min_area_ratio != config.EDGETAM_MEMORY_GATE_MIN_AREA_RATIO
                or self.memory_gate_max_area_ratio != config.EDGETAM_MEMORY_GATE_MAX_AREA_RATIO
                or any(value != getattr(config, key) for key, value in self.fixed)):
            raise ValueError("RunSpec thresholds differ from this tracking build")

    def to_dict(self):
        data = asdict(self)
        if self.version == 1:
            del data["tray_core_donor_memory_skip"]
        if self.motion.settle_policy is None:
            del data["motion"]["settle_policy"]
        return {**data, "auto_recovery_retry_delays": list(self.auto_recovery_retry_delays),
                "fixed": dict(self.fixed)}

    def manifest_fields(self):
        return {"run_spec": self.to_dict(), **self.donor_fields(), "tray_core_guard": self.tray_core_guard,
                "static_unit_reuse": self.static_unit_reuse,
                "static_reuse_heartbeat_interval": self.static_reuse_heartbeat_interval,
                "static_reuse_neighbor_mode": self.static_reuse_neighbor_mode,
                "memory_gate_mode": self.memory_gate_mode,
                "auto_recovery_overlap_reject_ratio": self.auto_recovery_overlap}

    @classmethod
    def from_dict(cls, data):
        try:
            legacy = isinstance(data, dict) and data.get("version") == 1
            names = {field.name for field in fields(cls)}
            if legacy:
                names.remove("tray_core_donor_memory_skip")
            fixed_names = _V1_FIXED if legacy else _FIXED
            if not isinstance(data, dict) or data.keys() != names:
                raise ValueError("Incomplete or unknown RunSpec fields")
            if not isinstance(data["auto_recovery_retry_delays"], list):
                raise ValueError("RunSpec retry delays must be a JSON array")
            fixed = data["fixed"]
            if not isinstance(fixed, dict) or fixed.keys() != set(fixed_names):
                raise ValueError("Invalid fixed RunSpec settings")
            spec = cls(**{**data, "motion": MotionSettings(**data["motion"]),
                          "tray_stability": TrayStability(**data["tray_stability"]),
                          "fixed": tuple((key, fixed[key]) for key in fixed_names),
                          "auto_recovery_retry_delays": tuple(data["auto_recovery_retry_delays"])})
            if spec.to_dict() != data:
                raise ValueError("Noncanonical RunSpec")
            return spec
        except (TypeError, KeyError, OverflowError) as exc:
            raise ValueError("Invalid RunSpec") from exc

    def __post_init__(self):
        for field in fields(self):
            value = getattr(self, field.name)
            if field.type in (str, int, bool) and type(value) is not field.type:
                raise ValueError(f"Invalid scalar for {field.name}")
            if field.type is float and field.name != "auto_recovery_overlap" and type(value) not in (float, int):
                raise ValueError(f"Invalid number for {field.name}")
        if self.version not in (1, 2) or self.mode not in ("live", "offline"):
            raise ValueError("Unsupported RunSpec version or mode")
        if self.tray_search != "adaptive" or self.static_reuse_policy_version != 3:
            raise ValueError("Unsupported tray search or static reuse policy")
        if self.tracker != config.DEFAULT_TRACKER or any(
                x is not None and (type(x) is not str or not x) for x in (self.model_id, self.tracker_model)):
            raise ValueError("RunSpec requires edgetam and valid model identifiers")
        if self.inference_fps is not None and (type(self.inference_fps) not in (int, float)
                                              or not isfinite(self.inference_fps) or self.inference_fps <= 0):
            raise ValueError("inference-fps must be positive")
        validate_disappearance_seconds(self.disappearance_seconds)
        validate_memory_gate_mode(self.memory_gate_mode)
        if self.tray_core_donor_memory_skip and (self.version == 1 or not self.tray_core_guard
                                                or self.memory_gate_mode not in ("nominal", "seed")):
            raise ValueError("Donor memory skip requires tray core guard and nominal or seed memory gating")
        validate_static_reuse_neighbor_mode(self.static_reuse_neighbor_mode)
        for count in (self.static_reuse_heartbeat_interval, self.static_reuse_neighbor_margin_px):
            if count < 0:
                raise ValueError("Static reuse heartbeat and margin must be non-negative integers")
        thresholds = (self.memory_gate_min_area_ratio, self.memory_gate_max_area_ratio,
                      self.static_reuse_min_gray_std, self.static_reuse_min_correlation,
                      self.static_reuse_residual_threshold, self.static_reuse_max_changed_fraction)
        if (not all(map(isfinite, thresholds))
                or not 0 < self.memory_gate_min_area_ratio <= self.memory_gate_max_area_ratio
                or self.static_reuse_min_gray_std < 0 or self.static_reuse_residual_threshold < 0
                or not -1 <= self.static_reuse_min_correlation <= 1
                or not 0 <= self.static_reuse_max_changed_fraction <= 1):
            raise ValueError("Invalid memory or static reuse thresholds")
        if (type(self.fixed) is not tuple or any(type(pair) is not tuple or len(pair) != 2 or type(pair[0]) is not str
                                               for pair in self.fixed)
                or tuple(key for key, _ in self.fixed) != (_V1_FIXED if self.version == 1 else _FIXED)
                or any(type(value) not in (bool, int, float, str) or type(value) is not type(getattr(config, key))
                       or isinstance(value, float) and not isfinite(value)
                       for key, value in self.fixed)):
            raise ValueError("Invalid fixed RunSpec threshold")
        if self.version == 2:
            policy = self.core_policy
            if (policy.donor_policy_version != 1 or policy.donor_min_restored_pixels < 1
                    or not 0 < policy.donor_min_native_fraction <= 1
                    or not 0 < policy.donor_min_core_fraction <= 1):
                raise ValueError("Invalid tray core donor policy")
        if type(self.motion) is not MotionSettings or type(self.tray_stability) is not TrayStability:
            raise ValueError("Invalid motion or tray stability settings")
        if self.version == 2 and self.motion.settle_policy is None:
            raise ValueError("RunSpec v2 requires motion.settle_policy")
        delays, ttl = validate_policy(self.auto_recovery_retry_delays, self.review_candidate_ttl,
                                      dormant_stop_propagation=self.dormant_stop_propagation)
        object.__setattr__(self, "auto_recovery_retry_delays", delays)
        object.__setattr__(self, "review_candidate_ttl", ttl)
        object.__setattr__(self, "auto_recovery_overlap", validate_overlap_limit(self.auto_recovery_overlap))


def _model_identity(value):
    """Keep named models portable. The runtime guard fingerprints local snapshot contents."""
    if not isinstance(value, (str, Path)) or not str(value):
        raise ValueError("A model identifier must be a name or a local path")
    path = Path(value)
    return None if path.is_absolute() or path.exists() else path.as_posix()


def resolve_run_spec(mode, *, tracker=config.DEFAULT_TRACKER, tracker_model=None, model_id="facebook/sam3",
                     inference_fps=config.DEFAULT_INFERENCE_FPS, memory_gate_mode="nominal",
                     auto_recovery_overlap=config.AUTO_RECOVERY_OVERLAP_REJECT_RATIO,
                     auto_recovery_retry_delays=(), review_candidate_ttl=None, dormant_stop_propagation=False,
                     tray_core_guard=None, tray_core_donor_memory_skip=None, static_unit_reuse=None,
                     static_reuse_heartbeat_interval=config.STATIC_REUSE_HEARTBEAT_INTERVAL,
                     static_reuse_neighbor_mode=config.STATIC_REUSE_NEIGHBOR_MODE):
    live = mode == "live"
    return RunSpec(
        version=2, mode=mode, tracker=tracker, model_id=_model_identity(model_id),
        tracker_model=_model_identity(_MODEL_ID if tracker_model is None else tracker_model),
        inference_fps=inference_fps, disappearance_seconds=config.TRACKING_DISAPPEARANCE_SECONDS,
        tray_search="adaptive", static_reuse_policy_version=3,
        tray_core_guard=live and config.EDGETAM_TRAY_CORE_GUARD_ENABLED if tray_core_guard is None else tray_core_guard,
        tray_core_donor_memory_skip=(config.EDGETAM_TRAY_CORE_DONOR_MEMORY_SKIP_ENABLED
                                     if tray_core_donor_memory_skip is None else tray_core_donor_memory_skip),
        static_unit_reuse=live and config.STATIC_UNIT_REUSE_ENABLED if static_unit_reuse is None else static_unit_reuse,
        static_reuse_heartbeat_interval=static_reuse_heartbeat_interval,
        static_reuse_neighbor_mode=static_reuse_neighbor_mode,
        static_reuse_neighbor_margin_px=config.STATIC_REUSE_NEIGHBOR_MARGIN_PX,
        static_reuse_min_gray_std=config.STATIC_REUSE_MIN_GRAY_STD,
        static_reuse_min_correlation=config.STATIC_REUSE_MIN_CORRELATION,
        static_reuse_residual_threshold=config.STATIC_REUSE_RESIDUAL_THRESHOLD,
        static_reuse_max_changed_fraction=config.STATIC_REUSE_MAX_CHANGED_FRACTION,
        memory_gate_mode=memory_gate_mode, memory_gate_min_area_ratio=config.EDGETAM_MEMORY_GATE_MIN_AREA_RATIO,
        memory_gate_max_area_ratio=config.EDGETAM_MEMORY_GATE_MAX_AREA_RATIO,
        auto_recovery_overlap=auto_recovery_overlap, auto_recovery_retry_delays=auto_recovery_retry_delays,
        review_candidate_ttl=review_candidate_ttl, dormant_stop_propagation=dormant_stop_propagation,
        motion=MotionSettings(**config.MOTION_PARAMETERS),
        tray_stability=TrayStability(config.TRAY_STABLE_CENTROID_PCT, config.TRAY_STABLE_MIN_MASK_IOU,
                                     config.TRAY_FAILED_RETRY_SECONDS),
        fixed=tuple((key, getattr(config, key)) for key in _FIXED))


def flat_behavior(manifest):
    """Collect aliases one at a time so later keys cannot conceal contradictions."""
    aliases = {"auto_recovery_overlap_reject_ratio": "auto_recovery_overlap", "memory_gate": "memory_gate_mode",
               "gate": "memory_gate_mode", "overlap": "auto_recovery_overlap", "policy": "recovery_policy",
               "model": "model_id", "motion_parameters": "motion"}
    names = {field.name for field in fields(RunSpec)} - {"version"}
    names.update(("recovery_policy", "static_reuse_predicate", "tray_core_donor_policy"))
    flat = {}
    for key, value in manifest.items():
        name = aliases.get(key, key)
        if name in names:
            if name in ("model_id", "tracker_model") and value is not None:
                value = _model_identity(value)
            if name in flat and (type(flat[name]) is not type(value) or flat[name] != value):
                raise ValueError(f"Contradictory behavioral field {key}")
            flat[name] = value
    return flat


def behavioral_identity(manifest):
    """Keep absent legacy settings unknown. Never backfill them from current defaults."""
    flat = flat_behavior(manifest)
    if "run_spec" not in manifest:
        return flat
    spec = RunSpec.from_dict(manifest["run_spec"])
    expected = {**spec.to_dict(), **spec.donor_fields(), "recovery_policy": spec.recovery_policy,
                "static_reuse_predicate": spec.static_reuse_predicate}
    for key, value in flat.items():
        if key not in expected or type(value) is not type(expected[key]) or value != expected[key]:
            raise ValueError(f"{key} contradicts run_spec")
    return spec
