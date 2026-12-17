"""Application settings edited before starting the video frontend."""

from pathlib import Path

from components.tracking import defaults as tracking

# Source-video seconds of consecutive missing-mask observations before failure.
TRACKING_DISAPPEARANCE_SECONDS = 10.0
CL06_MIN_AREA_RATIO = tracking.CL06_MIN_AREA_RATIO
CL06_MAX_AREA_RATIO = tracking.CL06_MAX_AREA_RATIO
D05_RECOVERY_CONSECUTIVE_OBSERVATIONS = tracking.D05_RECOVERY_CONSECUTIVE_OBSERVATIONS
DEFAULT_TRACKER = "edgetam"
DEFAULT_INFERENCE_FPS = 1

# Inclusive area-ratio bounds for retaining ordinary EdgeTAM memory.
EDGETAM_MEMORY_GATE_MIN_AREA_RATIO = tracking.EDGETAM_MEMORY_GATE_MIN_AREA_RATIO
EDGETAM_MEMORY_GATE_MAX_AREA_RATIO = tracking.EDGETAM_MEMORY_GATE_MAX_AREA_RATIO

# Static-unit in-place gating and per-object temporal memory freezing (Live EdgeTAM default, 2026-12-08).
STATIC_UNIT_REUSE_ENABLED = True
STATIC_REUSE_MIN_GRAY_STD = 8.0
STATIC_REUSE_MIN_CORRELATION = 0.85
STATIC_REUSE_RESIDUAL_THRESHOLD = 15.0
STATIC_REUSE_MAX_CHANGED_FRACTION = 0.10
STATIC_REUSE_HEARTBEAT_INTERVAL = 0
STATIC_REUSE_NEIGHBOR_MARGIN_PX = 24
STATIC_REUSE_NEIGHBOR_MODES = ("off", "visual_1hop")
STATIC_REUSE_NEIGHBOR_MODE = "off"

# Fixed photo cores protect published masks in ordinary Live EdgeTAM.
EDGETAM_TRAY_CORE_GUARD_ENABLED = True
EDGETAM_TRAY_CORE_DONOR_MEMORY_SKIP_ENABLED = False
EDGETAM_TRAY_CORE_DONOR_POLICY_VERSION = tracking.EDGETAM_TRAY_CORE_DONOR_POLICY_VERSION
EDGETAM_TRAY_CORE_DONOR_MIN_RESTORED_PIXELS = tracking.EDGETAM_TRAY_CORE_DONOR_MIN_RESTORED_PIXELS
EDGETAM_TRAY_CORE_DONOR_MIN_NATIVE_FRACTION = tracking.EDGETAM_TRAY_CORE_DONOR_MIN_NATIVE_FRACTION
EDGETAM_TRAY_CORE_DONOR_MIN_CORE_FRACTION = tracking.EDGETAM_TRAY_CORE_DONOR_MIN_CORE_FRACTION
EDGETAM_TRAY_CORE_INSET_PX = 4
EDGETAM_TRAY_CORE_EXPIRY_SECONDS = 40.0
EDGETAM_TRAY_CORE_MIN_GRAY_STD = tracking.EDGETAM_TRAY_CORE_MIN_GRAY_STD
EDGETAM_TRAY_CORE_MIN_CORRELATION = tracking.EDGETAM_TRAY_CORE_MIN_CORRELATION
EDGETAM_TRAY_CORE_RESIDUAL_THRESHOLD = tracking.EDGETAM_TRAY_CORE_RESIDUAL_THRESHOLD
EDGETAM_TRAY_CORE_MAX_CHANGED_FRACTION = tracking.EDGETAM_TRAY_CORE_MAX_CHANGED_FRACTION
EDGETAM_TRAY_CORE_CHALLENGER_MIN_COVERAGE = tracking.EDGETAM_TRAY_CORE_CHALLENGER_MIN_COVERAGE
EDGETAM_TRAY_CORE_RELOCATION_MAX_COVERAGE = tracking.EDGETAM_TRAY_CORE_RELOCATION_MAX_COVERAGE
EDGETAM_TRAY_CORE_RELOCATION_MIN_OUTSIDE = tracking.EDGETAM_TRAY_CORE_RELOCATION_MIN_OUTSIDE

# Trial mask-stability gates, relative to the last actual rectangle fit.
TRAY_STABLE_CENTROID_PCT = 5.0
TRAY_STABLE_MIN_MASK_IOU = 0.90
TRAY_FAILED_RETRY_SECONDS = 5.0

# User-selected experimental retrieval thresholds, not calibrated probabilities.
AUTO_RECOVERY_ENABLED = True
AUTO_RECOVERY_SIMILARITY = 0.70
AUTO_RECOVERY_MARGIN = 0.10
AUTO_RECOVERY_MIN_AREA_RATIO = tracking.AUTO_RECOVERY_MIN_AREA_RATIO
AUTO_RECOVERY_MAX_AREA_RATIO = tracking.AUTO_RECOVERY_MAX_AREA_RATIO
AUTO_RECOVERY_PROMPT = "miniature"
AUTO_RECOVERY_DETECTION_THRESHOLD = 0.30
# Trial overlap guard for manual/reviewed recovery commits; minor edge contact below this ratio is trimmed.
RECOVERY_OVERLAP_REJECT_RATIO = 0.20
# Automatic recovery overlap guard (2026-12-02): trim minor edge contact strictly below this ratio; 0.0 enforces strict 1-px rejection.
AUTO_RECOVERY_OVERLAP_REJECT_RATIO = 0.20

# Experimental tray-motion event thresholds, measured in geometry-source time.
MOTION_POSITION_TOLERANCE_MM = 30.0
MOTION_ROTATION_TOLERANCE_DEG = 30.0
MOTION_SETTLE_SECONDS = 5.0
MOTION_POSITION_SETTLE_MM = 10.0
MOTION_ROTATION_SETTLE_DEG = 5.0
MOTION_MAX_SETTLE_GAP_SECONDS = 3.0
MOTION_MIN_SETTLE_SAMPLES = 3

MOTION_PARAMETERS = dict(settle_policy="longest_valid_suffix",
                         position_tolerance_mm=MOTION_POSITION_TOLERANCE_MM,
                         rotation_tolerance_deg=MOTION_ROTATION_TOLERANCE_DEG,
                         settle_seconds=MOTION_SETTLE_SECONDS, position_settle_mm=MOTION_POSITION_SETTLE_MM,
                         rotation_settle_deg=MOTION_ROTATION_SETTLE_DEG,
                         max_settle_gap_seconds=MOTION_MAX_SETTLE_GAP_SECONDS,
                         min_settle_samples=MOTION_MIN_SETTLE_SAMPLES)

# Live Move sampling. Only deterministic counts limit the search.
MOVE_STATION_STEP_MM = 12.7
MOVE_ANGLE_STEP_DEG = 7.5
MOVE_MIN_ANGLE_STEP_DEG = 3.75
MOVE_DISCONTINUITY_DISTANCE_MM = 25.4
MOVE_FRONTIER_CELL_MM = 25.4
MOVE_FRONTIER_HEADING_BIN_DEG = 15.0
MOVE_FRONTIER_ROUNDS = 1
MOVE_MAX_SECOND_STATIONS = None
MOVE_MAX_RAYS = None
MOVE_REFINE_SECOND_PIVOT = True

MOVE_PARAMETERS = dict(station_step_mm=MOVE_STATION_STEP_MM, angle_step_deg=MOVE_ANGLE_STEP_DEG,
                       min_angle_step_deg=MOVE_MIN_ANGLE_STEP_DEG,
                       discontinuity_distance_mm=MOVE_DISCONTINUITY_DISTANCE_MM,
                       frontier_cell_mm=MOVE_FRONTIER_CELL_MM,
                       frontier_heading_bin_deg=MOVE_FRONTIER_HEADING_BIN_DEG,
                       frontier_rounds=MOVE_FRONTIER_ROUNDS, max_second_stations=MOVE_MAX_SECOND_STATIONS,
                       max_rays=MOVE_MAX_RAYS, refine_second_pivot=MOVE_REFINE_SECOND_PIVOT)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "outputs/sam3_registration"
DEFAULT_UNITS = PROJECT_ROOT / "inputs/units.video_estimate.json"
DEFAULT_BOARD_SIZE_IN = (72, 48)
