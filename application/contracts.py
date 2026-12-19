"""Published match data: detached metadata, shared read-only image storage."""
from dataclasses import dataclass, field, fields
from functools import wraps
from types import MappingProxyType
from collections.abc import Mapping

import cv2
import numpy as np


def _freeze_array(value):
    if value.dtype.hasobject:
        raise ValueError("Object arrays cannot be published as immutable pixels.")
    return np.frombuffer(value.tobytes(), dtype=value.dtype).reshape(value.shape)


class PixelCache:
    """Keep only the current display/observation arrays and the last sampled pair."""

    def __init__(self):
        self._scope = None
        self._current = self._sample = ()
        self._arrays = []
        self._revision = 0

    def update(self, scope, raw, current, terrain=None):
        self._check_scope(scope)
        sources = (raw, current.frame, current.prediction_frame, current.geometry_frame,
                   (current.prediction or {}).get("masks"), terrain)
        if not self._current or any(a is not b for a, b in zip(sources, self._current)):
            self._current = sources
            self._revision += 1
            self._evict()
        return self._revision

    def retain_sample(self, scope, sample):
        self._check_scope(scope)
        pair = sample["raw_frame"], sample["frame"]
        if not self._sample or any(a is not b for a, b in zip(pair, self._sample)):
            self._sample = pair
            self._evict()

    def _check_scope(self, scope):
        if self._scope != scope:
            self._scope = scope
            self._current = self._sample = ()
            self._arrays.clear()

    def _evict(self):
        retained = self._current + self._sample
        self._arrays = [(source, pixels) for source, pixels in self._arrays
                        if any(source is item for item in retained)]

    def array(self, value):
        for source, pixels in self._arrays:
            if source is value:
                return pixels.view()
        pixels = _freeze_array(value)
        if any(value is item for item in self._current + self._sample):
            self._arrays.append((value, pixels))
            return pixels.view()
        return pixels


def freeze(value, pixels=None):
    if isinstance(value, np.ndarray):
        return _freeze_array(value) if pixels is None else pixels.array(value)
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item, pixels) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item, pixels) for item in value)
    if isinstance(value, set):
        return frozenset(freeze(item, pixels) for item in value)
    return value


def freeze_fields(owner, snapshot_type, pixels=None):
    return snapshot_type(**{field.name: freeze(getattr(owner, field.name), pixels) for field in fields(snapshot_type)})


@dataclass(frozen=True)
class FrameRef:
    generation: int
    frame_index: int
    timestamp_seconds: float
    source_size: tuple
    calibration_version: int


@dataclass(frozen=True)
class CommandReceipt:
    status: str
    reason: str = ""
    request_id: int | None = None
    value: object = None


def command(method):
    """Normalize expected input, file and OpenCV errors at the command boundary."""
    @wraps(method)
    def invoke(*args, **kwargs):
        try:
            result = method(*args, **kwargs)
        except (ValueError, OSError, cv2.error) as error:
            return CommandReceipt("rejected", str(error))
        return result if isinstance(result, CommandReceipt) else CommandReceipt("accepted", value=result)
    return invoke


@dataclass(frozen=True)
class BoardSnapshot:
    calibration_version: int
    source_size: tuple
    board_size_mm: tuple
    source_to_plane: object
    image_to_plane: object
    homography: object
    table_boundary: object


@dataclass(frozen=True)
class CurrentSnapshot:
    frame: object
    prediction: object
    prediction_frame: object
    prediction_metadata: object
    view_revision: int
    geometry_frame: object = None
    geometry_revision: int = 0
    overlay_epoch: int = 0


@dataclass(frozen=True)
class RosterSnapshot:
    types: object
    units: object
    bindings: object
    counters: object
    payload: object
    source: object
    registration_entries: tuple = ()

    @classmethod
    def from_roster(cls, roster, *, catalog=None):
        types, payload = (freeze(roster.types), freeze(roster.payload)) if catalog is None else catalog
        return cls(types=types, payload=payload, source=roster.source, units=freeze(roster.units),
                   bindings=freeze(roster.bindings), counters=freeze(roster.counters),
                   registration_entries=roster.registration_entries)


@dataclass(frozen=True)
class RulesSnapshot:
    fronts: object
    terrain: object
    track_facing: bool = True


@dataclass(frozen=True)
class TrackingSnapshot:
    status: str
    visibility: bool | None
    disappeared_time: float | None
    frame_index: int
    timestamp_seconds: float | None
    calibration_version: int
    active: bool
    last_accepted_position: object
    recovery_phase: str | None
    recovery_note: str | None
    recovery_update_error: str | None = None
    manual_recovery_required: bool = False


@dataclass(frozen=True)
class TerrainPromptSnapshot:
    draft_id: int = 0
    prompt_revision: int = 0
    result_revision: int | None = None
    reference: FrameRef | None = None
    points: tuple = ()
    busy: bool = False
    source_vertices: tuple | None = None
    polygon_image: tuple | None = None
    mask: np.ndarray | None = None
    error: str = ""
    can_use_sam: bool = False


@dataclass(frozen=True)
class WhatIfSnapshot:
    """Detached millimetre scene. Units include removed and unpositioned rows."""
    active: bool = False
    session_id: int = 0
    scene_revision: int = 0
    source_mode: str | None = None
    step_index: int | None = None
    timestamp_seconds: float | None = None
    background: np.ndarray | None = None
    background_to_plane: np.ndarray | None = None
    board_size_mm: tuple = ()
    units: Mapping = field(default_factory=lambda: MappingProxyType({}))
    terrain: tuple = ()
    geometry_complete: bool = False
    warnings: tuple = ()
    ghosts: tuple = ()
    overlapping_unit_ids: frozenset = frozenset()
    can_undo: bool = False
    dirty: bool = False
    query_epoch: int = 0
    query_revision: int = 0
    query_mode: str | None = None  # distance, los, or the movement order
    query_unit_ids: tuple = ()
    front_edge: int | None = None
    busy: bool = False
    result: Mapping | None = None
    error: str = ""


@dataclass(frozen=True)
class MatchSnapshot:
    revision: int
    stage: str
    mode: str
    source_ref: FrameRef
    source_image: object
    observation_ref: FrameRef | None
    board: BoardSnapshot
    current: CurrentSnapshot
    units: RosterSnapshot
    rules: RulesSnapshot
    tracking: object
    reference_folder: object
    playing: bool
    pending_play: bool
    registration_locked: bool
    startup_ready: bool
    model_failed: bool
    tracker_name: str
    tracker_initialized: bool
    load_progress: object
    inference_fps: float | None
    history_warning: str | None
    tray_status: str
    note: str
    registration_prompts: object
    recovery: object
    registration_unconfirmed: tuple[int, ...] = ()
    terrain_prompt: TerrainPromptSnapshot = TerrainPromptSnapshot()
    registration_finishing: bool = False
    closed: bool = False
    what_if: WhatIfSnapshot = WhatIfSnapshot()

    @property
    def registration_editable(self):
        return (not self.closed and self.stage == "register"
                and not self.registration_locked and not self.registration_finishing)
