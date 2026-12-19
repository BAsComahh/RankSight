"""Source clock, one serial model queue and accepted observations/history."""
from copy import deepcopy
from dataclasses import asdict, dataclass
from math import isfinite
from pathlib import Path
import sys
from time import perf_counter
import cv2
import numpy as np
from components.video_io import VideoSource
from components.motion_history import MotionRecorder
from . import config
from .recovery_policy import create_automatic_recovery
from .calibration import Calibration
from .recovery import Recovery
from .registration import Registration
from .replay import Replay
from .geometry import GeometryQueries
from .what_if import WhatIf
from .terrain_prompt import TerrainPrompt
from .contracts import CommandReceipt
from .diagnostics import open_fault_log, close_fault_log, write_runtime_diagnostics
from .task_worker import TaskRequest, TaskWorker
from .tray_worker import TrayWorker, build_tray_context, tray_fit_stats
from .tray_core_guard import TrayCoreLedger
from .static_unit_gate import StaticUnitLedger
from .run_spec import resolve_run_spec


@dataclass(frozen=True)
class CommandState:
    """Derived on the owner thread for each command. No second workflow state machine."""
    phase: str
    tool: str
    failed: bool
    initialized: bool
    ready: bool
    at_end: bool

    def require(self, action):
        if self.phase == "closed":
            raise ValueError("Match is closed.")
        if action == "reset":
            return
        if self.phase == "finishing" and action not in ("finish", "start", "cancel_finish"):
            raise ValueError("Registration is finishing. Cancel the pending action to resume editing.")
        if self.failed and action not in ("debug", "debug_action", "replay", "cancel_finish",
                                          "what_if_edit", "what_if_close"):
            raise ValueError("Resolve the tracking error with Reset before continuing.")
        if action in ("start", "finish", "cancel_finish"):
            if self.phase not in ("registration", "finishing", "locked"):
                raise ValueError("Playback has already started or is initializing.")
            if action == "start":
                if not self.ready:
                    raise ValueError("Wait for models and registration preparation before starting playback")
                if self.at_end:
                    raise ValueError("End of video interval. R restarts.")
            return
        if action == "registration":
            if self.phase != "registration":
                raise ValueError("Registration is locked. Reset to edit it again.")
            return
        if action == "profile" and self.phase in ("registration", "locked"):
            return
        if self.phase != "playback":
            raise ValueError("Wait for playback initialization before opening this tool.")
        # EOF still has a current observation. A cancelled write may still be committing.
        tools = {
            "debug": ("live",), "debug_action": ("debug",),
            "replay": ("live", "replay", "what_if"), "geometry": ("live",), "profile": ("live",),
            "what_if_open": ("live", "replay"),
            "what_if_edit": ("what_if",), "what_if_close": ("what_if",),
            "recalibrate": ("live",), "calibration_edit": ("calibration",),
            "recover": ("live", "recovery"), "recovery_edit": ("recovery",),
            # Remove can retire a target even during a write, under decision_lock.
            "roster": ("live", "recovery", "committing"),
        }
        if self.tool not in tools[action]:
            raise ValueError(f"Finish {self.tool} before using {action}.")
        if action in ("recover", "recovery_edit", "recalibrate", "roster") and not self.initialized:
            raise ValueError("Wait for tracking initialization.")


class MatchSession:
    def __init__(self, video, data, *, sample, device=None, start=0, seconds=None, output_dir=None,
                 profile=False, timing_dir=None, tracker_cache=None, offline_sampling=False, offline_resume_frame=None,
                 checkpoint_models=False, profile_stages=False, run_spec=None,
                 model_id=None, tracker_model=None, **behavior):
        mode = "offline" if offline_sampling else "live"
        if run_spec is None:
            for name in ("tray_core_guard", "tray_core_donor_memory_skip", "static_unit_reuse"):
                if name + "_enabled" in behavior:
                    if name in behavior:
                        raise ValueError(f"Duplicate option for {name}")
                    behavior[name] = behavior.pop(name + "_enabled")
            if model_id is not None:
                behavior["model_id"] = model_id
            run_spec = resolve_run_spec(mode, tracker_model=tracker_model, **behavior)
        elif behavior or run_spec.mode != mode:
            raise ValueError("RunSpec conflicts with session options")
        run_spec.validate_build_settings()
        self.run_spec = run_spec
        self.automatic_recovery = create_automatic_recovery(self)
        self.experimental_recovery = self.automatic_recovery.policy is not None
        if seconds is not None and (seconds <= 0 or not np.isfinite(seconds)):
            raise ValueError("seconds must be positive")
        self.disappearance_seconds = run_spec.disappearance_seconds
        self.recovery_observations = dict(run_spec.fixed)["D05_RECOVERY_CONSECUTIVE_OBSERVATIONS"]
        self.auto_recovery_overlap = run_spec.auto_recovery_overlap
        self.data = data
        self.offline_sampling = offline_sampling
        self.tray_core_guard = TrayCoreLedger(run_spec.core_policy)
        self.tray_core_guard_enabled = run_spec.tray_core_guard
        self.static_unit_reuse_enabled = run_spec.static_unit_reuse
        self.static_reuse_heartbeat_interval = run_spec.static_reuse_heartbeat_interval
        self.static_units = (StaticUnitLedger(run_spec.static_reuse_heartbeat_interval,
                                              run_spec.static_reuse_neighbor_mode,
                                              predicate=run_spec.static_reuse_predicate,
                                              neighbor_margin_px=run_spec.static_reuse_neighbor_margin_px)
                             if run_spec.static_unit_reuse else None)
        self.profile_stages = profile_stages
        self._offline_pending_frame = False
        self.data.motion_recorder = MotionRecorder(**asdict(run_spec.motion))
        self.output_dir = Path(output_dir) if output_dir is not None else config.DEFAULT_OUTPUT_DIR
        self._fault_file = open_fault_log(self.output_dir)
        dormant = self.automatic_recovery.dormant_object_ids if run_spec.dormant_stop_propagation else None
        self.worker = TaskWorker(run_spec, device, profile=profile, timing_dir=timing_dir, tracker_cache=tracker_cache,
                                 model_id=model_id, tracker_model=tracker_model,
                                 profile_stages=profile_stages, dormant_snapshot=dormant,
                                 excluded_snapshot=self._operator_excluded_objects)
        self.trays = TrayWorker(
            self.worker.tray_stability,
            on_drop=self._retire_static_geometry if self.static_units is not None else None,
        )
        self.source = None
        try:
            if checkpoint_models:
                from .offline_checkpoint import pin_model_sources

                pin_model_sources(self.worker)
            self.worker.submit(TaskRequest("load", generation=0))
            self.source = VideoSource(video)
            if offline_resume_frame is None:
                self.data.current.frame = self.source.read_at(start)
            elif not offline_sampling or not 0 <= offline_resume_frame < self.source.frame_count:
                raise ValueError("Invalid offline checkpoint source frame")
            else:
                self.data.current.frame = self.source.read_frame(offline_resume_frame)
        except Exception:
            if self.source is not None:
                self.source.close()
            self.worker.close()
            self.trays.close()
            close_fault_log(self._fault_file)
            raise
        self.initial_frame = self.data.current.frame
        self.registration_start_frame = self.source.frame_index
        self.data.board.source_size = self.data.current.frame.shape[1::-1]
        self.start = start
        self.playback_seconds = seconds
        self.end_index = self.source.frame_count - 1
        if seconds is not None:
            self.end_index = min(self.end_index, int((start + seconds) * self.source.fps) - 1)
        self.inference_fps = run_spec.inference_fps
        self.load_progress = None
        self.pending_trays = set()
        self.tray_versions = {}
        self._geometry_visible = set()
        self.generation = 0
        self.needs_reset = False
        self.needs_load = False
        self.needs_prepare = offline_resume_frame is None
        self.startup_ready = False
        self.model_failed = self.closed = self.playing = False
        self.pending_play = False
        self.playback_started = False
        self.prediction_raw_frame = None
        self.presented_frame = None
        self.registration = Registration(self, sample)
        self.terrain_prompt = TerrainPrompt(self)
        self.deferred_registration = None
        self.calibration = Calibration(self, sample)
        self.recovery = Recovery(self, sample)
        self.geometry = GeometryQueries(self, authorize=lambda: self.commands.require("geometry"))
        self.what_if = WhatIf(self)
        self.replay = Replay(self, authorize=lambda: self.commands.require("replay"),
                             on_open=self.what_if.clear)
        self._debug_was_playing = None
        self.next_inference_time = 0.0
        self.last_submitted_frame = -1
        self.retired_histories = []
        self._history_errors = ()
        self.configure_trays()
        self.note = "Loading SAM3 and preparing the first frame. Confirm the table boundary first."

    @property
    def registration_locked(self):
        return self.data.reference_folder is not None

    @property
    def registration_finishing(self):
        return self.deferred_registration is not None

    @property
    def commands(self):
        phase = ("closed" if self.closed else "finishing" if self.registration_finishing else
                 "starting" if self.pending_play else "playback" if self.playback_started else
                 "locked" if self.registration_locked else "registration")
        tool = ("committing" if self.recovery.committing else "debug" if self.debug_paused else
                "what_if" if self.what_if.active else "replay" if self.replay.active else
                "calibration" if self.calibration.active else
                "recovery" if self.recovery.active else "live")
        return CommandState(phase, tool, self.model_failed, self.worker.tracker_initialized,
                            self.startup_ready, self.source.frame_index >= self.end_index)

    @property
    def debug_paused(self):
        return self._debug_was_playing is not None

    def pause_debug(self):
        self.commands.require("debug")
        self._debug_was_playing = self.playing
        self.pause_source()

    def resume_debug(self):
        self.commands.require("debug_action")
        was_playing, self._debug_was_playing = self._debug_was_playing, None
        if was_playing:
            self.resume_source()

    def present(self, sample):
        if self.closed:
            raise ValueError("Match is closed.")
        self.presented_frame = sample

    def publish_note(self, message):
        if not self.model_failed:
            self.note = message

    def begin_playback(self, now):
        self.playback_started = True
        if self.worker.tracker_initialized:
            self.start_stream(now)
        else:
            self.pending_play = True
            self.note = f"Initializing {self.worker.tracker_name} from registered masks before starting the video."
            self.schedule(now)
        self.mark_changed()
        return CommandReceipt("pending" if self.pending_play else "accepted", request_id=self.generation)

    def prepare_table(self, *, repeat):
        if repeat:
            # A running load still owns its success or failure.
            request = self.worker.request
            if request and request["kind"] == "prepare":
                self.generation += 1
                self.needs_reset = True
            if self.startup_ready:
                self.needs_reset = True
            self.trays.invalidate()
            self.needs_prepare = True
            self.startup_ready = False
            self.presented_frame = None
        self.cancel_terrain_registration()

    def replace_prompts(self):
        request = self.worker.request
        if request and request["kind"] == "trays":
            self.pending_trays.update(self.registration.valid_tray_targets(request))
        self.generation += 1
        self.terrain_prompt.clear()
        self.mark_changed()
        self.note = "Point undone. Updating initial-frame prompts; please wait before saving."

    def accept_manual_masks(self, prediction, snapshot):
        self.data.accept_observation(prediction, snapshot["frame"], snapshot["metadata"])
        self.prediction_raw_frame = snapshot["raw_frame"]

    def advance_inference_clock(self, frame, *, immediate=False):
        if frame is not None:
            self.last_submitted_frame = max(self.last_submitted_frame, frame)
        self.next_inference_time = perf_counter() + (0 if immediate else self.inference_interval)

    def install_recalibration(self, request, draft):
        """Install the validated replacement before re-homing recovery episodes."""
        self.trays.invalidate()
        self._clear_geometry_ledgers()
        self.data.board, self.data.rules = draft["board"], draft["rules"]
        self.data.current.frame = self._warp_frame(self.source.frame)
        self.initial_frame = request["raw_frame"]
        self.registration_start_frame = request["metadata"]["frame_index"]
        self.data.record_calibration(request["metadata"])
        self.data.calibrations[-1]["unseeded_units"] = draft["unseeded_units"]
        self.advance_inference_clock(self.registration_start_frame)
        self.pending_trays.clear()
        self.generation += 1
        self.automatic_recovery.recalibrated(request["metadata"])

    def refresh_visibility(self):
        self._geometry_visible = self._visible_geometry_ids()

    @property
    def inference_interval(self):
        return 0.0 if self.inference_fps is None else 1 / self.inference_fps

    def _reset_session_state(self, reason):
        self._debug_was_playing = None
        self.cancel_terrain_registration()
        self._clear_geometry_ledgers()
        self.trays.invalidate()
        self.pending_trays.clear()
        self.tray_versions.clear()
        self._geometry_visible.clear()
        self.automatic_recovery.invalidate(reason, reset=True)
        self.recovery._cancel(force=True)
        self.presented_frame = None
        self.playing = self.pending_play = self.playback_started = False
        self.worker.tracker_initialized = False
        self.generation += 1
        self.needs_reset = True
        self.needs_load = not self.worker.models_loaded
        self.startup_ready = self.model_failed = False
        self.last_submitted_frame = -1
        self.next_inference_time = 0

    def restore_checkpoint(self, state, trays):
        """Restore a drained offline slot before reattaching model and candidate sessions."""
        from .offline_checkpoint import _SESSION

        if (not self.offline_sampling or self.worker.busy or self.trays.busy or self.pending_trays
                or self.closed or self.playback_started or self._offline_pending_frame):
            raise ValueError("Restore requires an idle offline session")
        if state.keys() != set(_SESSION) or trays.keys() != {"epoch", "attempts"}:
            raise ValueError("Incompatible session or tray checkpoint state")
        for key in _SESSION:
            setattr(self, key, state[key])
        self.trays.epoch, self.trays.attempts = trays["epoch"], trays["attempts"]

    def resume_checkpoint(self, *, start_frame, frame):
        if (self.registration_start_frame != start_frame or self.worker.tracker.source_frame != frame
                or self.data.current.prediction_metadata["frame_index"] != frame):
            raise ValueError("Restored checkpoint frame mismatch")
        self.worker.tracker_initialized = self.startup_ready = self.playback_started = True

    def install_registration(self, draft, folder):
        """Install a validated registration in the source and history lifecycle."""
        data, metadata = self.data, draft["metadata"]
        self._reset_session_state("Registration archive loaded")
        old_source, self.source = self.source, draft["source"]
        old_source.close()
        self.start = metadata["frame_index"] / self.source.fps
        self.end_index = self.source.frame_count - 1
        if self.playback_seconds is not None:
            self.end_index = min(self.end_index, int((self.start + self.playback_seconds) * self.source.fps) - 1)
        self.initial_frame = draft["raw"]
        self.registration_start_frame = metadata["frame_index"]
        self.prediction_raw_frame = draft["raw"]
        self.needs_prepare = False
        self.registration.restore_draft_prompts(metadata.get("clicks", []))
        data.board, data.units, data.rules = draft["board"], draft["roster"], draft["rules"]
        data.current.frame, data.current.prediction = draft["frame"], None
        data.tracking.clear()
        data.history.clear()
        data.global_history.clear()
        data.calibrations.clear()
        self.configure_trays()
        self.pending_trays.clear()
        data.reference_folder = folder
        data.record_calibration(metadata)
        data.start_history(folder, metadata)
        data.accept_observation(draft["prediction"], draft["frame"], metadata,
                                disappearance_seconds=self.disappearance_seconds,
                                recovery_observations=self.recovery_observations)
        data.record_history(kind="registration")
        self.mark_changed()
        print(f"New run: {folder}", flush=True)
        self.note = f"Loaded {len(draft['prediction']['object_ids'])} saved masks. Preparing tracking; Start video when ready. New run: {folder}"

    def _history_stores(self):
        current = [self.data.history_store] if self.data.history_store is not None else []
        return current + self.retired_histories

    @property
    def history_warning(self):
        failed = [store for store in self._history_stores() if store.error is not None]
        if not failed:
            return None
        count = sum(store.pending_count for store in failed)
        return f"History not saved: {count} updates pending. Retrying; RAM may grow. {failed[0].error}"

    def _poll_history(self):
        self.data.poll_history()
        for store in self.retired_histories[:]:
            store.poll()
            if not store.pending_count:
                store.close()
                self.retired_histories.remove(store)
        errors = tuple((str(store.path), store.error) for store in self._history_stores() if store.error is not None)
        if errors != self._history_errors:
            for path, error in errors:
                print(f"History not saved: {path}: {error}. Retrying; pending data retained in RAM.", file=sys.stderr, flush=True)
                write_runtime_diagnostics(self, "history_error", error=error, extra={"history_path": path})
            if not errors and self._history_errors:
                print("History writes resumed; any remaining queued updates are draining.", flush=True)
            self._history_errors = errors

    def _warp_frame(self, frame):
        if self.data.board.homography is None:
            return frame
        return cv2.warpPerspective(frame, self.data.board.homography["matrix"], self.data.board.homography["output_size"])

    def frame_metadata(self, *, board=None, frame=None, source_metadata=None):
        board = self.data.board if board is None else board
        frame = self.data.current.frame if frame is None else frame
        metadata = self.source.metadata() if source_metadata is None else dict(source_metadata)
        if board.homography is not None:
            metadata.update(
                coordinate_space="rectified_table_pixels", image_size=list(frame.shape[1::-1]),
                source_image_size=list(board.source_size), calibration_version=board.calibration_version,
                homography={key: value.tolist() if isinstance(value, np.ndarray) else value
                            for key, value in board.homography.items()},
            )
            if board.image_to_plane is not None:
                metadata.update(image_to_plane=board.image_to_plane.tolist(), board_size_mm=list(board.board_size_mm))
        return metadata

    def configure_trays(self, object_ids=None, *, refit=True):
        context = build_tray_context(self.data.board, self.data.units)
        self.worker.tray_context = context if context["image_to_plane"] is not None else None
        sizes = context["sizes"]
        targets = (set(object_ids) if object_ids is not None else
                   set(sizes) | set((self.data.current.prediction or {}).get("object_ids", ())))
        self.invalidate_trays(targets)
        if refit:
            self.pending_trays.update((targets & sizes.keys()) - self.registration.unconfirmed)

    def _advance_tray_versions(self, targets):
        # Visibility edges retire fits without shortening the Guard's temporary-loss lease.
        for obj in targets:
            self.trays.attempts.pop(obj, None)
            self.tray_versions[obj] = self.tray_versions.get(obj, 0) + 1

    def invalidate_trays(self, object_ids):
        """Invalidate only edited objects; a running fit cannot restore their old trays."""
        targets = set(object_ids)
        if not targets:
            return
        self._advance_tray_versions(targets)
        self.tray_core_guard.invalidate(targets)
        if self.static_units is not None:
            self.static_units.invalidate(targets)
        self.pending_trays.difference_update(targets)
        current = self.data.current
        if current.prediction is not None:
            current.prediction = self._without_trays(current.prediction, targets)

    @staticmethod
    def _without_trays(prediction, targets):
        result = dict(prediction)
        for key in ("trays", "tray_errors", "static_reuse_trays", "tray_attempts"):
            if key in result:
                result[key] = {obj: row for obj, row in result[key].items() if obj not in targets}
        if "reused_object_ids" in result:
            reused = [obj for obj in result["reused_object_ids"] if obj not in targets]
            result["reused_object_ids"] = reused
            if result.get("static_reuse") is not None:
                result["static_reuse"] = {**result["static_reuse"], "reused_ids": reused}
        return result

    def _operator_excluded_objects(self):
        removed, awaiting = self.data.operator_exclusions()
        return removed | awaiting

    def merge_tray_attempts(self, request, *, target=None):
        excluded = self._operator_excluded_objects()
        valid = self.registration.valid_tray_targets(request) if request["kind"] == "trays" else None
        self.trays.attempts.update({obj: row for obj, row in (request.get("tray_attempts") or {}).items()
                                    if obj not in excluded and (target is None or obj == target)
                                    and (valid is None or obj in valid)})

    def accept_recovery_commit(self, request, prediction, object_id, *, method):
        """Publish a consumed recovery after its controller has checked ownership."""
        current = self.data.current.prediction
        geometry = current.get("geometry_metadata") or {}
        metadata = request["metadata"]
        same_frame = all(geometry.get(key) == metadata.get(key) for key in
                         ("frame_index", "timestamp_seconds", "calibration_version"))
        # The worker fitted a private snapshot. A live batch or an earlier target
        # may already have published authoritative rows while that snapshot ran.
        prediction = dict(prediction)
        if same_frame:
            for key in ("trays", "tray_errors"):
                rows = {obj: row for obj, row in current.get(key, {}).items() if obj != object_id}
                if object_id in prediction.get(key, {}):
                    rows[object_id] = prediction[key][object_id]
                prediction[key] = rows
        else:
            # No common Live geometry exists. Only freshly fitted normal rows may
            # accompany this target, never another uncommitted automatic result.
            others = set(request.get("automatic_applied", ())) - {object_id}
            prediction = self._without_trays(prediction, others)
        if "static_reuse_trays" in current:
            sources = {obj: row for obj, row in current["static_reuse_trays"].items() if obj != object_id}
            prediction["static_reuse_trays"] = sources
            if not same_frame:
                prediction["trays"] = {obj: row for obj, row in prediction.get("trays", {}).items()
                                       if obj in sources or row.get("observation_kind") != "static_reuse"}
        self.data.accept_recovery(prediction, request["frame"], metadata, object_id,
                                  source=self.source.metadata(), disappearance_seconds=self.disappearance_seconds,
                                  method=method, recovery_observations=self.recovery_observations)
        self.merge_tray_attempts(request, target=object_id)
        self.prediction_raw_frame = request.get("raw_frame")
        self.refresh_visibility()

    def fail_recovery(self, object_id, method, error):
        self.data.fail_recovery(object_id, self.source.metadata(), method=method, error=error)
        self.refresh_visibility()

    def _clear_geometry_ledgers(self):
        self.tray_core_guard.clear()
        if self.static_units is not None:
            self.static_units.clear()

    def _retire_static_geometry(self, request, *, only=None):
        ledger = self.static_units
        if ledger is not None:
            metadata = request["metadata"]
            epochs = request.get("static_reuse_epochs")
            if only is not None:
                epochs = {obj: epoch for obj, epoch in (epochs or {}).items() if obj in only}
            ledger.retire_pending_batch(request["generation"], metadata.get("calibration_version"),
                                        metadata["frame_index"], metadata["timestamp_seconds"],
                                        epochs)

    def _tray_core_enabled(self):
        return self.tray_core_guard_enabled

    def _tray_core_scope(self, frame, metadata):
        return self._rectified_scope(frame, metadata) if self._tray_core_enabled() else None

    def _rectified_scope(self, frame, metadata):
        if not self.playback_started:
            return None
        if (metadata.get("coordinate_space") != "rectified_table_pixels"
                or metadata.get("calibration_version") != self.data.board.calibration_version
                or tuple(metadata.get("image_size", ())) != frame.shape[1::-1]
                or metadata.get("timestamp_seconds") is None or not isfinite(metadata["timestamp_seconds"])):
            return None
        return self.generation, self.data.board.calibration_version, frame.shape[:2]

    def _tray_core_ids(self, *, require_healthy=False):
        prediction = self.data.current.prediction or {}
        inactive = set(prediction.get("inactive_ids", ()))
        dormant = self.automatic_recovery.dormant_unit_ids()
        return {obj for obj in prediction.get("object_ids", ())
                if obj not in inactive and (uid := self.data.units.bindings.get(obj)) is not None and uid not in dormant
                and (state := self.data.tracking.get(uid)) is not None and state.active
                and (not require_healthy or (state.status == "tracking" and state.visibility))}

    def _static_unit_scopes(self, scope):
        if scope is None or self.worker.tray_context is None:
            return {}
        sizes = self.worker.tray_context["sizes"]
        roster = self.data.units
        manual = {self.recovery.manual_target, self.recovery.review_unit_id}
        return {obj: (*scope, roster.units[uid]["type_id"], tuple(sizes[obj]))
                for obj in self._tray_core_ids(require_healthy=True) if obj in sizes
                and (uid := roster.bindings[obj]) not in manual
                and self.data.tracking[uid].recovery_phase is None}

    def _static_propagation_options(self, values, backend):
        options = {"profile_stages": True} if self.profile_stages else {}
        ledger = self.static_units
        if ledger is None:
            return options
        frame, metadata = values["frame"], values["metadata"]
        scope = self._rectified_scope(frame, metadata)
        stamp, frame_index = metadata["timestamp_seconds"], metadata["frame_index"]
        previous = self.data.current.prediction
        if scope is None or stamp <= self.data.current.prediction_metadata["timestamp_seconds"]:
            ledger.clear()
            return {**options, "frozen_masks": {}, "static_reuse_epochs": ledger.snapshot_epochs(backend.object_ids),
                    "static_wake_reasons": {obj: "scope" for obj in backend.object_ids}}
        plan = ledger.plan_frame(
            scope, frame, frame_index, stamp, backend.index + 1, backend.object_ids,
            unit_scopes=self._static_unit_scopes(scope), last_trays=previous.get("trays", {}),
            last_masks=dict(zip(previous["object_ids"], previous["masks"])),
        )
        return {**options, "frozen_masks": {obj: ref.saved_mask for obj, ref in plan.frozen_refs.items()},
                "static_references": plan.frozen_refs, "static_reuse_epochs": plan.epochs,
                "static_wake_reasons": plan.wake_reasons}

    def _reject_stale_static_rows(self, request, prediction):
        reused = prediction.get("reused_object_ids", ())
        if not reused:
            return prediction
        ledger, epochs = self.static_units, request["static_reuse_epochs"]
        mask_epochs = request.get("static_mask_epochs", epochs)
        stale = {obj for obj in reused if not ledger.matches_epoch(obj, mask_epochs)}
        accepted = [obj for obj in reused if obj not in stale]
        references = request["static_references"]
        if stale:
            masks = prediction["masks"].copy()
            masks[[row for row, obj in enumerate(prediction["object_ids"]) if obj in stale]] = False
            prediction = {**prediction, "masks": masks, "reused_object_ids": accepted,
                          "static_reuse": {**prediction["static_reuse"], "reused_ids": accepted,
                                           "stale_reuse_ids": sorted(stale)}}
        prediction["static_reuse_trays"] = {
            obj: {**references[obj].saved_tray, "source_observation_frame_index": references[obj].reference_frame_index,
                  "source_observation_timestamp_seconds": references[obj].reference_source_time}
            for obj in accepted if ledger.matches_epoch(obj, epochs)
        }
        return prediction

    def mark_changed(self, *, geometry=True):
        self.data.current.view_revision += 1
        if geometry:
            self.data.current.geometry_revision += 1

    def source_sample(self):
        return {"frame": self.data.current.frame, "metadata": self.frame_metadata(),
                "generation": self.generation, "raw_frame": self.source.frame}

    def tray_status(self):
        if self.data.board.image_to_plane is None:
            return "NO CALIB"
        if not self.worker.tray_context["sizes"]:
            return "NO SIZES"
        if self.data.current.prediction is None:
            return "WAIT MASK"
        trays = self.data.current.prediction.get("trays", {})
        if trays:
            return f"ON ({len(trays)})"
        if self.data.current.prediction.get("tray_errors"):
            return "CHECK FIT"
        if self.pending_trays or self.worker.busy or self.trays.busy:
            return "FITTING"
        return "NO FIT"

    def start_stream(self, now=None):
        self.data.rules.fronts.clear()
        self.refresh_visibility()
        if not self.offline_sampling:
            self.resume_source(now)
        self.pending_play = False

    def request_offline_frame(self, index):
        if (not self.offline_sampling or not self.worker.tracker_initialized or self.closed or self.model_failed
                or self.worker.busy or self.trays.busy or self._offline_pending_frame):
            raise RuntimeError("Finish the current offline sample before advancing")
        if not self.source.frame_index < index <= self.end_index:
            raise ValueError("Offline samples must advance to a valid, later source frame")
        self.data.current.frame = self._warp_frame(self.source.read_frame(index))
        self._offline_pending_frame = True
        self.schedule()

    def resume_source(self, now=None):
        self.play_start = perf_counter() if now is None else now
        self.play_start_frame = self.source.frame_index
        self.playing = True

    def schedule(self, now=None):
        try:
            self._schedule(now)
        finally:
            self.automatic_recovery.schedule_complete()

    def defer_registration(self, action, *, start=False):
        if not self.worker.busy or self.worker.request["kind"] != "terrain_segment":
            return None
        self.terrain_prompt.clear()
        if self.deferred_registration is None or start:
            self.deferred_registration = action
        self.note = "Finishing terrain inference before completing registration."
        return CommandReceipt("pending", self.note)

    def cancel_terrain_registration(self):
        self.deferred_registration = None
        self.terrain_prompt.clear()

    def _schedule(self, now):
        if self.closed or self.model_failed:
            return
        registration, calibration = self.registration, self.calibration
        now = perf_counter() if now is None else now
        self.worker.tray_excluded = {obj for obj, uid in self.data.units.bindings.items()
                                     if (state := self.data.tracking.get(uid)) is not None
                                     and (not state.active or state.status == "failed")}
        self.automatic_recovery.observe()
        observation = self.data.current.prediction or {}
        self.pending_trays.difference_update(observation.get("unavailable_ids", ()), observation.get("inactive_ids", ()))
        if self.worker.busy:
            return
        if calibration.submit_pending():
            return
        if self.needs_reset:
            self.needs_reset = False
            self.worker.submit(TaskRequest("reset", generation=self.generation))
        elif self.needs_load:
            self.needs_load = False
            self.worker.submit(TaskRequest("load", generation=self.generation))
        elif self.needs_prepare and self.data.board.homography is not None:
            self.needs_prepare = False
            self.worker.submit(TaskRequest("prepare", frame=self.data.current.frame, metadata=self.frame_metadata(), generation=self.generation))
        elif (request := self.recovery.take_request()) is not None:
            kind, values = request
            options = self._static_propagation_options(values, self.worker.tracker) if kind == "propagate" else {}
            self.worker.submit(TaskRequest(kind, **values, **options, previous_trays=self.trays.attempts if kind == "recovery_commit" else None))
            if kind == "propagate":
                self.last_submitted_frame = values["metadata"]["frame_index"]
                self.next_inference_time = now + self.inference_interval
        elif (request := registration.take_pending_request()) is not None:
            kind, values = request
            self.worker.submit(TaskRequest(kind, **values, generation=self.generation, raw_frame=self.source.frame))
        elif self.pending_trays and self.data.current.prediction is not None:
            targets = tuple(sorted(self.pending_trays))
            self.pending_trays.clear()
            self.worker.submit(TaskRequest("trays", frame=self.data.current.prediction_frame,
                               metadata=self.frame_metadata(frame=self.data.current.prediction_frame,
                                                            source_metadata=self.data.current.prediction_metadata),
                               prediction=self.data.current.prediction, generation=self.generation, raw_frame=self.prediction_raw_frame,
                               tray_ids=targets, tray_versions={obj: self.tray_versions[obj] for obj in targets}))
        elif (terrain := self.terrain_prompt.take_request()) is not None:
            self.worker.submit(TaskRequest("terrain_segment", **terrain))
        elif self.pending_play and not self.worker.tracker_initialized:
            self.worker.submit(TaskRequest("start_tracker", frame=self.data.current.prediction_frame, metadata=self.data.current.prediction_metadata,
                               prediction=self.data.current.prediction, generation=self.generation, raw_frame=self.prediction_raw_frame,
                               registration_homography=self.data.board.homography,
                               previous_trays={**self.data.current.prediction.get("trays", {}), **self.trays.attempts}))
        elif not calibration.active and (request := self.automatic_recovery.take_request()) is not None:
            kind, values = request
            self.worker.submit(TaskRequest(kind, **values, previous_trays=self.trays.attempts))
        elif ((self._offline_pending_frame or (self.playing and now >= self.next_inference_time))
              and self.data.current.prediction is not None and not registration.updating_points):
            values = self.source_sample()
            backend = self.worker.tracker
            consumed = backend.source_frame
            if values["metadata"]["frame_index"] <= max(self.last_submitted_frame, consumed if consumed is not None else -1):
                return
            candidate = self.recovery.for_propagation()
            metadata = values["metadata"]
            scope = self._tray_core_scope(values["frame"], metadata)
            previous_time = self.data.current.prediction_metadata["timestamp_seconds"]
            if scope is not None and metadata["timestamp_seconds"] <= previous_time:
                scope = None
            references = (self.tray_core_guard.snapshot(
                scope, metadata["frame_index"], metadata["timestamp_seconds"], self._tray_core_ids(),
            ) if scope is not None else None)
            self.worker.submit(TaskRequest("propagate", **values, recovery_candidate=candidate, gate_live_memory=True,
                               automatic_candidates=self.automatic_recovery.candidates(), tray_core_references=references,
                               **self._static_propagation_options(values, backend)))
            self._offline_pending_frame = False
            self.last_submitted_frame = values["metadata"]["frame_index"]
            self.next_inference_time = now + self.inference_interval
        elif not self.playing:
            candidate = self.recovery.for_propagation()
            if candidate is not None and self.source.frame_index > candidate.backend.source_frame:
                self.worker.submit(TaskRequest("recovery_advance", **self.source_sample(), recovery_candidate=candidate))

    def _poll_trays(self):
        if self.model_failed:
            return
        ready = self.trays.take_ready()
        if ready is None:
            return
        self._accept_geometry(*ready)

    def _accept_geometry(self, request, prediction, error):
        if (request["generation"] != self.generation or request is not self.trays.awaiting
                or request["tray_epoch"] != self.trays.epoch):
            self.trays.accept(request, valid=False)
            self._retire_static_geometry(request)
            return
        current = self.data.current
        metadata = request["metadata"]
        previous = (current.prediction or {}).get("geometry_metadata")
        valid = (metadata.get("calibration_version") == self.data.board.calibration_version and
                 current.prediction is not None and metadata["frame_index"] <= current.prediction_metadata["frame_index"] and
                 (previous is None or metadata["frame_index"] >= previous["frame_index"]))
        versions = request["tray_versions"]
        stale = {obj for obj, version in versions.items() if self.tray_versions.get(obj, 0) != version}
        # An empty or entirely unavailable observation is still evidence of a gap.
        # A superseded observation has no authority, even if the fit raised.
        if not valid or (versions and len(stale) == len(versions)):
            self.trays.accept(request, valid=False)
            self._retire_static_geometry(request)
            return
        if error is not None:
            self.trays.accept(request, valid=False)
            self.worker.record_direct_geometry(request, prediction, error)
            if self.static_units is not None:
                active = self.worker.request
                self.static_units.geometry_gap(active if active and active["kind"] == "propagate" else None)
                current.prediction = {**current.prediction, "static_reuse_trays": {}}
                pending = self.trays.pending
                if pending is not None:
                    pending["reused_trays"] = {}
                    pending["prediction"]["static_reuse_trays"] = {}
            self.data.record_history(kind="tracking_gap", source=self.source.metadata(), geometry_gap=True)
            self.note = f"Tray update failed; mask tracking continues: {error}"
            return

        ledger = self.static_units
        epochs = request.get("static_reuse_epochs") or {}
        excluded = self._operator_excluded_objects()
        eligible = versions.keys() - stale - excluded
        eligible.difference_update(prediction.get("unavailable_ids", ()), prediction.get("inactive_ids", ()))
        if ledger is not None:
            eligible.difference_update(obj for obj in prediction.get("reused_object_ids", ())
                                       if not ledger.matches_epoch(obj, epochs))
        # A previously dormant ID may have been added by a same-frame commit.
        preserve = stale | (set(current.prediction.get("object_ids", ())) - versions.keys())
        rejected = versions.keys() - eligible
        if rejected:
            prediction = self._without_trays(prediction, rejected)
            epochs = {obj: epoch for obj, epoch in epochs.items() if obj in eligible}
            self._retire_static_geometry(request, only=rejected)
        request["tray_attempts"] = {obj: row for obj, row in request.get("tray_attempts", {}).items()
                                    if obj in eligible}
        if rejected and prediction.get("tray_fit_stats"):
            # Summaries describe only the published subset, including failed retries.
            prediction["tray_fit_stats"] = tray_fit_stats(
                prediction["trays"], prediction["tray_errors"], request["tray_attempts"])
        if not self.trays.accept(request):
            self._retire_static_geometry(request)
            return
        self.worker.record_direct_geometry(request, prediction)
        reused = prediction.get("reused_object_ids", ())
        prediction = self.data.accept_geometry(prediction, request["frame"], metadata, preserve=preserve)
        guard = prediction.get("tray_core_guard")
        if (guard is not None and "error" not in guard
                and metadata["frame_index"] == current.prediction_metadata["frame_index"]
                and metadata["timestamp_seconds"] == current.prediction_metadata["timestamp_seconds"]):
            scope = self._tray_core_scope(request["frame"], metadata)
            if scope is not None:
                try:
                    # An untouched owner is identical to its native row. Native winner
                    # rows are exclusive, so other published rows cannot overlap it.
                    self.tray_core_guard.accept_geometry(
                        scope, metadata["frame_index"], metadata["timestamp_seconds"], request["frame"],
                        prediction["object_ids"], prediction["masks"], prediction["trays"],
                        self._tray_core_ids(require_healthy=True) & eligible,
                        touched_ids=set(guard["touched_ids"]) | set(reused),
                    )
                except Exception as guard_error:
                    print(f"Tray core reference skipped: {guard_error}", file=sys.stderr, flush=True)
        consumed = self.data.record_history(source=self.source.metadata(),
                                            observation=(prediction, request["frame"], metadata), tracking=request["tracking"],
                                            current_tracking_ids=preserve | excluded)
        if ledger is not None and consumed:
            accepted_seq = self.data._history_sequence
            recorder, unit_ids = self.data.motion_recorder, self.data.units.bindings
            reused_set = set(reused)
            scope = self._rectified_scope(request["frame"], metadata)
            unit_scopes = self._static_unit_scopes(scope) if scope is not None else {}
            clipped_ids = set(request.get("static_clipped_ids") or ()) | set(
                (prediction.get("static_reuse") or {}).get("conflict_active_ids", ()))
            guard_touched = set((guard or {}).get("touched_ids", ()))
            touched_ids = guard_touched | clipped_ids
            ledger.validate_pending_geometry(
                request["generation"], metadata, epochs, prediction, unit_scopes=unit_scopes, unit_ids=unit_ids,
                recorder=recorder, accepted_seq=accepted_seq, reused_ids=reused_set, touched_ids=touched_ids,
            )
            ledger.invalidate(obj for obj in prediction.get("tray_errors", {})
                              if obj in eligible and obj not in reused_set and ledger.matches_epoch(obj, epochs))
            ledger.reconcile_history(unit_ids, recorder)
            latest = current.prediction_metadata["frame_index"]
            if scope is not None and metadata["frame_index"] == latest:
                ledger.accept_geometry(
                    scope, request["frame"], latest, metadata["timestamp_seconds"], prediction["frame_idx"],
                    prediction["object_ids"], prediction["masks"], prediction["trays"], latest_frame_index=latest,
                    unit_scopes=unit_scopes, unit_ids=unit_ids, epochs=epochs, touched_ids=touched_ids, reused_ids=reused_set,
                    arm_state_fn=lambda uid: recorder.static_arm_state(uid, expected_sequence=accepted_seq),
                )
        elif ledger is not None:
            self._retire_static_geometry(request)
        self.mark_changed()
        self.note = self._tracking_note()

    def _tracking_note(self):
        prediction = self.data.current.prediction or {}
        times = prediction.get("timings_seconds") or {}
        backend = prediction.get("tracking_backend", "model")
        mask_time = times.get("worker_operation", prediction.get("inference_seconds", 0.0))
        tray_time = times.get("tray_fit", 0.0)
        if not isinstance(tray_time, (int, float, np.number)):
            tray_time = 0.0
        stats = prediction.get("tray_fit_stats") or {}
        detail = (f" (reuse {stats.get('reused', 0)}, refit {stats.get('refitted', 0)}, "
                  f"retry wait {stats.get('retry_wait', 0)})" if stats else "")
        return f"Mask ({backend}) {mask_time:.2f}s | tray {tray_time:.2f}s{detail}"

    def _visible_geometry_ids(self):
        prediction = self.data.current.prediction or {}
        unavailable = set(prediction.get("unavailable_ids", ())) | set(prediction.get("inactive_ids", ()))
        return {obj for obj, mask in zip(prediction.get("object_ids", ()), prediction.get("masks", ()))
                if obj not in unavailable and mask.any()}

    def _queue_geometry(self, request):
        prediction = self.data.current.prediction
        metadata = request["metadata"]
        scope = self._tray_core_scope(request["frame"], metadata)
        guard = prediction.get("tray_core_guard", {})
        if scope is not None and "error" not in guard:
            self.tray_core_guard.accept_propagation(
                scope, metadata["frame_index"], metadata["timestamp_seconds"], self._tray_core_ids(), guard,
                preserved_ids=prediction.get("reused_object_ids", ()),
            )
        visible = self._visible_geometry_ids()
        ledger = self.static_units
        if ledger is not None:
            scope = self._rectified_scope(request["frame"], metadata)
            if scope is not None:
                ledger.accept_propagation(scope, metadata["frame_index"], metadata["timestamp_seconds"],
                    prediction["frame_idx"], prediction, epochs=request.get("static_reuse_epochs") or {},
                    wake_reasons=request.get("static_wake_reasons") or {})
            ledger.invalidate((self._geometry_visible - visible) | set(guard.get("touched_ids", ())))
        if visible != self._geometry_visible:
            lost = self._geometry_visible - visible
            self._advance_tray_versions(self._geometry_visible ^ visible)
            if lost:
                self.data.record_history(kind="tracking_gap", source=self.source.metadata(),
                    interruptions=[self.data.units.bindings[obj] for obj in lost if obj in self.data.units.bindings])
            self._geometry_visible = visible
            self.data.current.geometry_revision += 1
        if not self.pending_trays:
            static_reuse = prediction.get("static_reuse") or {}
            clipped_ids = set(static_reuse.get("conflict_active_ids", ()))
            clipped_ids.update(obj for obj, pixels in static_reuse.get("clipped_pixels", {}).items() if pixels)
            self.trays.offer(request, prediction, self.data.tracking, tray_versions=self.tray_versions,
                             static_reuse_epochs=request.get("static_reuse_epochs"),
                             static_wake_reasons=request.get("static_wake_reasons"), static_clipped_ids=clipped_ids,
                             reused_trays=prediction.get("static_reuse_trays"))
        else:
            self._retire_static_geometry(request)

    def _wait_for_live_trays(self):
        """Leave a completed recovery in its serial slot until its observation is recorded."""
        request = self.worker.request
        if (request is None or request["kind"] not in ("automatic_recovery", "recovery_commit")
                or request["generation"] != self.generation):
            return False
        result = self.worker.peek()
        if result is None:
            return True
        request = result.request
        # Even a failed or cancelled consumed write will invalidate the live batch.
        # Let that batch supply the other units' observations before locking the target.
        if not (request.get("recovery_consumed") or request.get("automatic_consumed")):
            if result.error is not None:
                return False
            if request["kind"] == "automatic_recovery":
                if not self.automatic_recovery.valid(request) or request.get("automatic_error"):
                    return False
            elif request["recovery_candidate"].cancelled.is_set():
                return False
        metadata = request["metadata"]
        return (metadata.get("calibration_version") == self.data.board.calibration_version
                and self.trays.has_live_frame(self.generation, self.data.board.calibration_version,
                                              metadata["frame_index"]))

    def advance(self, now=None):
        registration, calibration = self.registration, self.calibration
        if self.closed:
            return
        now = perf_counter() if now is None else now
        self._poll_trays()
        completed = None if self._wait_for_live_trays() else self.worker.poll()
        if completed is not None and self.model_failed:
            # Drain the slot without publishing a late mask, prompt or deferred action.
            self.automatic_recovery.discard_result(completed.request)
            completed = None
        if completed is not None and completed[0]["kind"] == "terrain_segment":
            self.terrain_prompt.accept(*completed)
            action, self.deferred_registration = self.deferred_registration, None
            if action is not None:
                receipt = action(now)
                if receipt.status == "rejected":
                    self.note = receipt.reason
            completed = None
        if completed is not None:
            request, prediction, error = completed
            diag_error = error or request.get("automatic_error") or request.get("candidate_error")
            if diag_error is not None or request.get("runtime_diagnostics") is not None:
                write_runtime_diagnostics(self, "task_error" if diag_error is not None else request["kind"],
                                        request=request, error=diag_error)
            if request["generation"] == self.generation:
                if request["kind"] == "automatic_recovery":
                    self.automatic_recovery.accept_worker_result(request, prediction, error)
                    prediction = error = None
                elif request["kind"].startswith("recovery_"):
                    self.recovery.accept_worker_result(request, prediction, error)
                    prediction = error = None
                elif request.get("recovery_candidate") is not None:
                    self.recovery.accept(request, request.get("candidate_result"), request.get("candidate_error"))
                self.automatic_recovery.before_observation(request)
                registration.accept_prompt_result(request, prediction)
                if request["kind"] == "trays" and (self.data.current.prediction is None
                                                   or not registration.valid_tray_targets(request)):
                    prediction = error = None
                if request["kind"] == "recalibrate":
                    if not calibration.accept_result(request, prediction, error):
                        prediction = error = None
                if error is not None:
                    self._clear_geometry_ledgers()
                    self.trays.invalidate()
                    self.data.finish_motion("model_error", self.source.metadata())
                    self.model_failed = True
                    registration.discard_pending_prompts()
                    self.pending_trays.clear()
                    self.cancel_terrain_registration()
                    self.recovery._cancel(force=True)
                    self.note = f"Model/tracking error: {error}. R resets the session."
                elif prediction is not None:
                    prediction["accepted_at"] = perf_counter()
                    prediction = registration.merge_trays(request, prediction)
                    propagation = request["kind"] == "propagate"
                    if propagation and self.static_units is not None:
                        prediction = self._reject_stale_static_rows(request, prediction)
                    review = self.data.tracking.get(self.recovery.review_unit_id)
                    reviewing_failure = (review is not None and review.status == "failed"
                                         and not self.recovery.committing and self.recovery.manual_target is None)
                    accepted = self.data.accept_observation(
                        prediction, request["frame"], request["metadata"],
                        disappearance_seconds=self.disappearance_seconds if self.registration_locked else None,
                        resume_visible_masks=propagation, recovery_observations=self.recovery_observations,
                        dormant_ids=({uid for uid, episode in self.automatic_recovery.episodes.items()
                                      if episode.dormant} if self.experimental_recovery else ()))
                    if accepted:
                        if request["kind"] != "propagate":
                            self.merge_tray_attempts(request)
                        self.prediction_raw_frame = request.get("raw_frame")
                        if propagation:
                            if reviewing_failure and review.status == "tracking":
                                self.recovery.cancel()
                            self.automatic_recovery.after_main_observation(request)
                            self._queue_geometry(request)
                        if request["kind"] == "recalibrate":
                            self.refresh_visibility()
                            if self.registration_locked:
                                self.data.record_history(kind="recalibration", source=self.source.metadata())
                        if request["kind"] == "click":
                            self.last_submitted_frame = max(self.last_submitted_frame, request["metadata"]["frame_index"])
                            self.next_inference_time = now + self.inference_interval
                        elif request["kind"] == "replace":
                            self.last_submitted_frame = request["metadata"]["frame_index"]
                            self.next_inference_time = now + self.inference_interval
                        elif request["kind"] == "start_tracker":
                            self.start_stream(now)
                        self.mark_changed(geometry=request["kind"] != "propagate")
                        self.note = self._tracking_note()
                        if request["kind"] in ("click", "replace"):
                            self.note = "Mask updated. Assign its type to confirm and fit this unit's tray."
                elif request["kind"] == "replace":
                    self.last_submitted_frame = -1
                    self.note = ("Point undone. Manual masks remain." if self.data.current.prediction is not None else
                                 "Point undone. No objects remain; click to register again.")
                elif request["kind"] == "load":
                    self.note = ("Weights loaded. Preparing rectified first-frame features." if self.data.board.homography is not None else
                                 "Weights loaded. Confirm the table corners to focus the battlefield.")
                elif request["kind"] == "prepare":
                    self.startup_ready = True
                    self.note = f"SAM3 and first-frame features ready on {self.worker.predictor.device}. Segment targets; Tab labels."
                if (request["kind"] in ("reset", "load") and self.registration_locked and not self.playback_started
                        and self.worker.models_loaded and not self.needs_load and error is None):
                    self.startup_ready = True
                    self.note = "Saved registration loaded. Start video when ready."
            else:
                self.automatic_recovery.discard_result(request)
        if self.playing:
            target = min(self.end_index, self.play_start_frame + int((now - self.play_start) * self.source.fps))
            if target > self.source.frame_index:
                try:
                    self.data.current.frame = self._warp_frame(self.source.read_frame(target))
                except (OSError, ValueError, cv2.error) as error:
                    self.playing = False
                    self.publish_note(str(error))
            if target >= self.end_index:
                self.playing = False
                self.publish_note("Video interval complete. Final registration references are already saved.")
        self._poll_trays()
        self.trays.start((self.data.current.prediction or {}).get("trays", {}))
        self.schedule(now)
        self._poll_history()

        progress = self.worker.load_progress
        if progress != self.load_progress or progress is not None:
            self.load_progress = progress

    def pause_source(self):
        self.playing = False

    def reset(self):
        self.what_if._discard()
        self._reset_session_state("Registration reset")
        self.data.finish_motion("reset", self.source.metadata())
        if self.data.history_store is not None:
            self.retired_histories.append(self.data.history_store)
            self.data.history_store = None
        self.data.reference_folder = None
        self.data.history.clear()
        self.data.global_history.clear()
        self.data.motion_recorder.reset()
        self.data.tracking.clear()
        self.data.rules.fronts.clear()
        self.needs_prepare = True
        self.data.current.frame = self._warp_frame(self.source.read_frame(self.registration_start_frame))
        self.data.calibrations.clear()
        if self.data.board.homography is not None:
            self.data.record_calibration(self.frame_metadata())
        self.data.current.prediction = self.data.current.prediction_frame = self.data.current.prediction_metadata = None
        self.data.current.geometry_frame = None
        self.prediction_raw_frame = None
        self.mark_changed()
        self.note = "Reset. Old in-flight results will be discarded."

    def close(self):
        if self.closed:
            self.automatic_recovery.sync_manifests()
            return
        self.what_if.close()
        self.geometry.close()
        self.replay.close()
        self.closed = True
        self._debug_was_playing = None
        self.cancel_terrain_registration()
        self._clear_geometry_ledgers()
        try:
            try:
                self.automatic_recovery.invalidate("Session closed", reset=True)
            finally:
                self.recovery._cancel(force=True)
            self.playing = False
            self.data.finish_motion("session_closed", self.source.metadata())
        finally:
            self.worker.close()
            if self.experimental_recovery and (result := self.worker.peek()) is not None:
                self.automatic_recovery.discard_result(result.request, joined=True)
            self.source.close()
            self.trays.close()
            for store in self._history_stores():
                if not store.close():
                    print(f"History not saved on exit: {store.path}: {store.pending_count} updates remain in RAM; "
                          f"they will be lost when the process exits. {store.error}", file=sys.stderr, flush=True)
            write_runtime_diagnostics(self, "session_closed")
            close_fault_log(self._fault_file)
            self._fault_file = None
        self.automatic_recovery.sync_manifests()
