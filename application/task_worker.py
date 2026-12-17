"""Serialize model operations outside the playback/UI thread."""

from concurrent.futures import CancelledError, ThreadPoolExecutor
from copy import deepcopy
from collections import ChainMap
from collections.abc import Mapping
from dataclasses import asdict, dataclass, KW_ONLY
from types import MappingProxyType
from typing import NamedTuple
import importlib.metadata
import hashlib
import json
import sys
from pathlib import Path
from threading import Lock
from time import perf_counter
import traceback
from uuid import uuid4

import numpy as np

from .config import PROJECT_ROOT, AUTO_RECOVERY_ENABLED
from . import config
from .automatic_recovery import AREA_DIAGNOSTICS
from .run_spec import _model_identity
from .diagnostics import gpu_memory_diagnostics, process_memory_mib
from components.file_io import atomic_write_file
from components.sam3.video import VideoPredictor
from components.tracking import create_tracker
from components.tracking.status import nominal_pixel_areas, usable_propagation
from components.tracking.recovery import (candidate_overlap_diagnostics, clip_recovery_mask,
                                          evaluate_candidate_overlap)
from components.torch_runtime import bind_cuda_device
from components.tracking.hf_session import video_session_diagnostics


def default_timing_dir():
    return PROJECT_ROOT / "outputs/tracking_comparison" / f"sam_{uuid4().hex[:12]}"


def _point_ids(clicks):
    groups = {}
    for click in clicks:
        groups.setdefault(click["object_id"], []).append(click["click_id"])
    return groups


def _detached_candidate_error(error):
    # The request owns this error, so its traceback must not retain the worker frame.
    error.__cause__ = error.__context__ = None
    return error.with_traceback(None)


def _recovery_prediction(observation):
    prediction = {**observation, "object_ids": list(observation["object_ids"]),
                  "masks": observation["masks"].copy(), "timings_seconds": {}}
    if observation.get("object_score_logits") is not None:
        prediction["object_score_logits"] = list(observation["object_score_logits"])
    return prediction


@dataclass(frozen=True)
class TaskRequest:
    """Owner-side inputs. Copy pixel buffers, retain the actual decision and model handles."""
    kind: str
    _: KW_ONLY
    generation: int = 0
    frame: np.ndarray | None = None
    raw_frame: np.ndarray | None = None
    metadata: dict | None = None
    prediction: dict | None = None
    prompt: dict | tuple | None = None
    clicks: list | None = None
    registration_homography: dict | None = None
    calibration_token: object = None
    recovery_candidate: object = None
    recovery_object_id: int | None = None
    recovery_unit_id: str | None = None
    target_revision: int | None = None
    automatic_request: dict | None = None
    automatic_candidates: tuple = ()
    tray_context: dict | None = None
    previous_trays: dict | None = None
    tray_ids: tuple | None = None
    tray_versions: dict | None = None
    gate_live_memory: bool = False
    tray_core_references: tuple | None = None
    frozen_masks: dict | None = None
    profile_stages: bool = False
    static_reuse_epochs: dict | None = None
    static_wake_reasons: dict | None = None
    static_references: dict | None = None

    def capture(self, worker):
        values = vars(self).copy()  # asdict would copy candidates, Events and decision locks.
        for key in ("frame", "raw_frame", "metadata", "tray_versions", "static_reuse_epochs"):
            if values[key] is not None:
                values[key] = values[key].copy()
        values["clicks"] = deepcopy(self.clicks)
        if self.kind == "click":
            values["prompt"] = deepcopy(self.prompt)
        values["registration_homography"] = deepcopy(self.registration_homography)
        values["automatic_candidates"] = tuple(self.automatic_candidates)
        values["previous_trays"] = deepcopy({obj: row for obj, row in (self.previous_trays or {}).items()
                                             if obj not in worker.tray_excluded})
        values["tray_context"] = deepcopy(worker.tray_context if self.tray_context is None else self.tray_context)
        if self.kind in ("automatic_recovery", "recovery_commit"):
            values["prediction"] = deepcopy(self.prediction)
        if self.kind in ("propagate", "automatic_recovery", "recovery_commit"):
            dormant = tuple(worker.dormant_snapshot()) if worker.dormant_stop_propagation else ()
            values["excluded_dormant_object_ids"] = dormant
            values["excluded_object_ids"] = worker.excluded_snapshot(dormant)
        values["submitted_at"] = perf_counter()
        return MappingProxyType(values)


class CompletedTask(NamedTuple):
    request: Mapping
    prediction: dict | np.ndarray | None
    error: Exception | None


class TaskWorker:
    """One in-flight request; playback never waits for its result."""

    def __init__(self, run_spec, device=None, *, model_id=None, tracker_model=None,
                 profile=False, timing_dir=None, tracker_cache=None,
                 profile_stages=False, dormant_snapshot=None, excluded_snapshot=None):
        recovery_policy = run_spec.recovery_policy
        self.dormant_stop_propagation = run_spec.dormant_stop_propagation
        self.dormant_snapshot = dormant_snapshot
        self._operator_excluded_snapshot = excluded_snapshot
        self.decision_lock = Lock()
        self.target_revisions = {}
        self.missing_competitor_version = 0
        self.experimental_recovery = recovery_policy is not None
        self.run_spec = run_spec
        self.memory_gate_mode = run_spec.memory_gate_mode
        self.core_policy = run_spec.core_policy
        fixed = dict(run_spec.fixed)
        self.usable_bounds = fixed["CL06_MIN_AREA_RATIO"], fixed["CL06_MAX_AREA_RATIO"]
        self.auto_recovery_overlap = run_spec.auto_recovery_overlap
        profile = profile or timing_dir is not None
        self.tray_stability = run_spec.tray_stability
        model_id = run_spec.model_id if model_id is None else str(model_id)
        tracker_model = run_spec.tracker_model if tracker_model is None else str(tracker_model)
        if model_id is None or tracker_model is None:
            raise ValueError("A local model requires its runtime location")
        if _model_identity(model_id) != run_spec.model_id or _model_identity(tracker_model) != run_spec.tracker_model:
            raise ValueError("Model options conflict with RunSpec")
        self.predictor = VideoPredictor(model_id, device, profile=profile)
        self.tracker = create_tracker(run_spec.tracker, model_id=tracker_model, device=device, cache_dir=tracker_cache)
        self.tracker_name = run_spec.tracker
        self.automatic = None
        self.automatic_progress = None
        self.sam3_shared_weight_bytes = 0
        self.tray_excluded = set()
        if AUTO_RECOVERY_ENABLED:
            from components.tracking.automatic_recovery import AutomaticRecoveryEngine
            self.automatic = AutomaticRecoveryEngine(device)
        self.tracker_initialized = False
        self.tray_search = run_spec.tray_search
        self.timing_dir = None
        self._timing_lock = Lock()
        self._next_timing_warning = 0.0
        if profile:
            self.timing_dir = Path(timing_dir) if timing_dir is not None else default_timing_dir()
            self.timing_dir.mkdir(parents=True, exist_ok=True)
            runtime_cfg = self.tracker.runtime_config()
            run = {**run_spec.manifest_fields(), "profile_stages": profile_stages,
                   "model": model_id, "tracker": self.tracker_name,
                   "tracker_model": self.tracker.model_id,
                   "requested_device": device, "profile": True, "tray_search": self.tray_search,
                   "tray_stability": asdict(self.tray_stability),
                   "versions": {name: importlib.metadata.version(name) for name in ("torch", "transformers", "opencv-python")},
                   "model_precision": runtime_cfg["model_precision"],
                   "inference_state_device": runtime_cfg["inference_state_device"]}
            root = PROJECT_ROOT
            run["source_hashes"] = {name: hashlib.sha256((root / name).read_bytes()).hexdigest() for name in (
                "application/run_spec.py", "application/task_worker.py", "components/sam3/video/predictor.py",
                "components/boundary_detection/tray/detector.py",
                "components/boundary_detection/tray/batch.py", "components/boundary_detection/tray/temporal.py",
                "components/tracking/recovery.py", "components/tracking/automatic_recovery.py",
                "application/config.py", "application/tray_core_guard.py", "components/tracking/defaults.py",
                "components/tracking/tray_core_guard.py", "components/tracking/hf_session.py",
                "components/tracking/edgetam_session.py", "components/tracking/edgetam_compat.py",
                "components/tracking/edgetam_checkpoint.py", "components/tracking/dependencies.py",
                "application/automatic_recovery.py", "components/tracking/edgetam.py")}
            if recovery_policy is not None:
                run.update(recovery_policy=recovery_policy, recovery_policy_events=[])
                for name in ("application/recovery_policy.py", "application/session.py", "application/offline.py",
                             "components/tracking/status.py"):
                    run["source_hashes"][name] = hashlib.sha256((root / name).read_bytes()).hexdigest()
            self.run_manifest = run
            self._publish_run()
            print(f"Tracking timing log: {self.timing_dir}", flush=True)
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="sam3-video")
        self.future = self.request = None
        self.prompts = []
        self.tray_context = None
        self.last_diagnostics = None
        bind_cuda_device(device)

    @property
    def busy(self):
        return self.future is not None

    def _publish_run(self):
        path = self.timing_dir / "run.json"
        atomic_write_file(path, lambda stream: stream.write(json.dumps(self.run_manifest, indent=2)),
                          mode="w", encoding="utf-8", prefix=".run.", suffix=".json.tmp")

    def publish_policy(self, policy, events):
        if self.timing_dir is not None:
            self.run_manifest.update(recovery_policy=policy, recovery_policy_events=events)
            self._publish_run()

    @property
    def models_loaded(self):
        return self.predictor.model is not None and self.tracker.model is not None

    @property
    def load_progress(self):
        if self.automatic_progress is not None:
            return self.automatic_progress
        if self.request is not None and self.request["kind"] == "automatic_recovery":
            return ("Searching automatic unit recovery", None, None)
        if self.request is not None and self.request["kind"] == "recalibrate":
            return ("Rebuilding tracking for calibration", None, None)
        if self.request is not None and self.request["kind"] == "start_tracker":
            return self.tracker.load_progress or (f"Preparing {self.tracker_name} memory", None, None)
        return self.predictor.load_progress or self.tracker.load_progress

    def _automatic_recovery(self, request, output):
        batch = request["automatic_request"]
        output["automatic_rows"] = []
        output["automatic_applied"] = []
        output["automatic_consumed"] = []
        try:
            if self.automatic is None:
                raise ValueError("Automatic recovery is disabled")
            backend = self.tracker
            if backend.source_frame != request["metadata"]["frame_index"]:
                raise ValueError("Automatic search requires the current tracking observation")
            initial = request["prediction"]
            overlap_limit = batch["overlap_limit"]
            normal_set = set(batch["normal_ids"])
            occupied_units = [(obj, mask) for obj, mask in zip(initial["object_ids"], initial["masks"])
                              if obj in normal_set]
            occupied = np.zeros(request["frame"].shape[:2], bool)
            for _, mask in occupied_units:
                occupied |= mask
            seed_areas = backend.seed_pixel_areas()
            by_unit = {target["unit_id"]: seed_areas.get(target["object_id"]) for target in batch["targets"]}
            found = self.automatic.search(request["frame"], batch["reference_folder"], batch["targets"], occupied,
                                          prompt=batch["prompt"], detection_threshold=batch["detection_threshold"],
                                          similarity=batch["similarity"], margin=batch["margin"], cancelled=batch["cancelled"],
                                          alignment_targets=batch["unit_ids"], normal_masks=occupied_units,
                                          overlap_limit=overlap_limit, reference_seed_areas=by_unit,
                                          reference_seed_area_provenance="edgetam_registration_current_grid",
                                          area_scale_bounds=(config.AUTO_RECOVERY_MIN_AREA_RATIO, config.AUTO_RECOVERY_MAX_AREA_RATIO))
            rows, masks = found["rows"], found["masks"]
            output["automatic_rows"] = rows
            merged_prediction, review_results = _recovery_prediction(initial), {}
            from components.tracking.recovery import RecoveryCandidate
            # Commit raw automatic matches before supplemental ones, then seed reviews.
            for row in sorted(rows, key=lambda row: (not row["automatic"], row.get("aligned", False))):
                if batch["cancelled"].is_set():
                    break
                uid = row["unit_id"]
                if uid not in batch["unit_ids"]:
                    continue
                index = row["candidate_id"]
                if index is None:
                    continue
                obj = int(row["object_id"])
                try:
                    if row["automatic"] or index not in review_results:
                        allowed, clipped_mask, stats = evaluate_candidate_overlap(
                            masks[index], occupied_units, occupied=occupied, overlap_limit=overlap_limit,
                        )
                        candidate_error = None
                        if not allowed:
                            if (stats["max_neighbor_ratio"] < overlap_limit
                                    and stats["union_overlap_ratio"] < overlap_limit):
                                candidate_error = "Candidate has no unoccupied pixels left"
                            else:
                                candidate_error = "Candidate overlaps an occupied normal unit"
                        if not row["automatic"]:
                            candidate = None
                            if allowed:
                                try:
                                    draft = RecoveryCandidate(self._frame_cache_key(request)[:2])
                                    draft.requires_continuity = True
                                    draft.owner_releases = self.experimental_recovery
                                    draft.seed_mask(self.tracker, request["frame"], clipped_mask,
                                                    request["metadata"]["frame_index"])
                                    candidate = draft
                                except Exception as error:
                                    candidate_error = str(error)
                            review_results[index] = candidate, stats, candidate_error

                    if not row["automatic"]:
                        candidate, stats, candidate_error = review_results[index]
                    row.update(candidate_overlap_diagnostics(stats))
                    if candidate_error is not None:
                        raise ValueError(candidate_error)
                    if row["automatic"]:
                        def mark_consumed():
                            with batch["decision_lock"]:
                                if (batch["cancelled"].is_set() or batch["unit_decisions"].get(uid) in ("manual", "removed")
                                        or not self.target_current(uid, batch["target_revisions"][uid])):
                                    raise ValueError("Automatic recovery was cancelled for this unit")
                                if self.missing_competitor_version != batch["missing_competitor_version"]:
                                    raise ValueError("Missing identities changed during the search")
                                batch["unit_decisions"][uid] = "applying"
                                output["automatic_consumed"].append(obj)

                        protected_ids = normal_set | set(output["automatic_applied"])
                        new_mask = self._merge_recovery_target(
                            request, output, merged_prediction, obj, clipped_mask, mark_consumed, protected_ids=protected_ids,
                        )
                        output["automatic_applied"].append(obj)
                        occupied_units.append((obj, new_mask))
                        occupied |= new_mask
                        row["published_mask_area"] = int(np.count_nonzero(new_mask))
                    else:
                        row["candidate"] = candidate
                except Exception as error:
                    if obj in output["automatic_consumed"]:
                        row["update_error"] = str(error) or type(error).__name__
                    row["reason"] = f"Recovery requires manual input: {error}"
            return merged_prediction if output["automatic_applied"] else None
        except Exception as error:
            output["automatic_error"] = str(error)
            return None

    def diagnostics(self, request=None):
        device = self.predictor.device or self.tracker.device
        candidates = () if request is None else request.get("automatic_candidates", ())
        manual = None if request is None else request.get("recovery_candidate")
        return {
            "process_memory": process_memory_mib(),
            "gpu": gpu_memory_diagnostics(device),
            "predictor_session": video_session_diagnostics(self.predictor.session),
            "tracker_session": video_session_diagnostics(self.tracker.session),
            "automatic_candidates": len(candidates),
            "sam3_shared_weight_bytes": self.sam3_shared_weight_bytes,
            "manual_candidate": bool(manual is not None and getattr(getattr(manual, "backend", None), "session", None) is not None),
        }

    def _load_models(self, request):
        self.predictor.load()
        self.tracker.load()
        if self.timing_dir is not None:
            self.run_manifest.update(self.tracker.runtime_config())
            self._publish_run()
        if self.automatic is not None:
            self.automatic_progress = ("Loading recovery SAM text and DINO models", None, None)
            try:
                self.automatic.load()
            except Exception as error:
                print(f"Automatic recovery unavailable; manual recovery retained: {error}", flush=True)
            else:
                from components.sam3.segmenter import share_sam3_vision_weights

                self.automatic_progress = ("Checking shared SAM3 vision weights", None, None)
                self.sam3_shared_weight_bytes = share_sam3_vision_weights(self.predictor, self.automatic.segmenter)
            finally:
                self.automatic_progress = None

    def _prepare_initial_frame(self, request):
        self.predictor.prepare_initial_frame(request["frame"], source_frame=request["metadata"]["frame_index"],
                                             cache_key=self._frame_cache_key(request))

    @staticmethod
    def _frame_cache_key(request):
        metadata = request["metadata"]
        return request["generation"], metadata["calibration_version"], metadata["frame_index"]

    def _check_candidate_scope(self, request, candidate):
        if candidate.scope != self._frame_cache_key(request)[:2]:
            raise ValueError("Recovery candidate belongs to an expired session or calibration")

    def clear_terrain_session(self):
        # Queue behind any active inference without occupying the request slot.
        self.executor.submit(self.predictor.clear_terrain_session)

    def _reset_models(self, request):
        self.predictor.reset()
        self.tracker.reset()
        self.tracker_initialized = False
        self.prompts.clear()
        if self.automatic is not None:
            self.automatic.reset_references()

    _MODEL_LIFECYCLE = {"load": _load_models, "prepare": _prepare_initial_frame, "reset": _reset_models}

    def _propagate(self, request, output):
        if not self.tracker_initialized:
            raise ValueError("Finish the registered-mask handoff before tracking")
        backend = self.tracker
        options = {}
        if request.get("frozen_masks") is not None:
            options["frozen_masks"] = request["frozen_masks"]
        if request.get("profile_stages"):
            options["profile_stages"] = True
        gate_main = self.memory_gate_mode == "cond_only" or request.get("gate_live_memory")
        options["memory_gate_mode"] = self.memory_gate_mode if gate_main else "off"
        options["memory_area_bounds"] = (self.run_spec.memory_gate_min_area_ratio,
                                         self.run_spec.memory_gate_max_area_ratio)
        if request.get("gate_live_memory"):
            options["tray_core_donor_memory_skip"] = self.run_spec.tray_core_donor_memory_skip
        if request.get("tray_core_references") is not None:
            options["tray_core_references"] = request["tray_core_references"]
            options["core_policy"] = self.core_policy
        areas = (nominal_pixel_areas(request["tray_context"])
                 if request["metadata"].get("coordinate_space") == "rectified_table_pixels" else {})
        if options.get("memory_gate_mode") in ("nominal", "cond_only"):
            options["tray_pixel_areas"] = areas
        backend.sync_dormant_objects(request["excluded_object_ids"])
        source_frame = request["metadata"]["frame_index"]
        timed = self.experimental_recovery and self.timing_dir is not None
        if timed:
            output["attempted_object_ids"] = list(backend.object_ids)
            started = perf_counter()
        try:
            prediction = backend.propagate(request["frame"], source_frame=source_frame, **options)
        finally:
            if timed:
                output["main_propagate_seconds"] = perf_counter() - started
        if timed:
            output["active_propagated_object_ids"] = list(prediction.get("decoded_object_ids", prediction["object_ids"]))
        candidate = request.get("recovery_candidate")
        if candidate is not None:
            if candidate.cancelled.is_set():
                if not getattr(candidate, "owner_releases", False):
                    candidate.release()
            else:
                try:
                    self._check_candidate_scope(request, candidate)
                    output["candidate_result"] = candidate.advance(request["frame"], request["metadata"]["frame_index"])
                except Exception as error:
                    output["candidate_error"] = _detached_candidate_error(error)
        output["automatic_updates"] = []
        for candidate in request.get("automatic_candidates", ()):
            if candidate.cancelled.is_set():
                if not self.experimental_recovery:
                    candidate.release()
                continue
            try:
                # The offer may transfer while this operation runs. Its current owner decides on loss.
                options = {"enforce_continuity": False} if self.experimental_recovery else {}
                self._check_candidate_scope(request, candidate)
                result = candidate.advance(request["frame"], request["metadata"]["frame_index"], **options)
                output["automatic_updates"].append((candidate, result, None))
            except Exception as error:
                output["automatic_updates"].append((candidate, None, _detached_candidate_error(error)))
        return usable_propagation(prediction, areas, area_bounds=self.usable_bounds,
                                  take_ownership=prediction.pop("_owns_stacked_masks", False))

    def _merge_recovery_target(self, request, output, prediction, obj, mask, on_consumed, *, protected_ids=None):
        ids, masks = prediction["object_ids"], prediction["masks"]
        if protected_ids is None:
            excluded = set(prediction.get("unavailable_ids", ())) | set(prediction.get("inactive_ids", ()))
            allowed = {other for other in ids if other != obj and other not in excluded}
        else:
            allowed = {other for other in protected_ids if other != obj}
        frozen_occupied = np.zeros(mask.shape, bool)
        for other, other_mask in zip(ids, masks):
            if other in allowed:
                frozen_occupied |= other_mask
        preserved = output.setdefault("recovery_memory_presence_preserved", {}).setdefault(str(obj), {})
        applied = set(output.get("automatic_applied", ()))
        excluded_rows = set(request["excluded_object_ids"]) - applied
        self.tracker.sync_dormant_objects(excluded_rows)
        waking = obj not in self.tracker.object_ids
        try:
            corrected = self.tracker.update_mask(
                request["frame"], obj, mask, source_frame=request["metadata"]["frame_index"],
                on_consumed=on_consumed, protected_mask=frozen_occupied, memory_presence_preserved=preserved,
            )
            corrected_index = corrected["object_ids"].index(obj)
            new_mask = corrected["masks"][corrected_index]
            scores, corrected_scores = prediction.get("object_score_logits"), corrected.get("object_score_logits")
            score = corrected_scores[corrected_index] if corrected_scores is not None else None
            if obj in ids:
                index = ids.index(obj)
                masks[index] = new_mask
                if scores is None and corrected_scores is not None:
                    scores = prediction["object_score_logits"] = [None] * len(ids)
                if scores is not None:
                    scores[index] = score
            else:
                order = self.tracker.registration_order
                preceding = set(order[:order.index(obj)])
                index = sum(other in preceding for other in ids)
                merged_masks = np.concatenate((masks[:index], new_mask[None], masks[index:]))
                if scores is None and corrected_scores is not None:
                    scores = [None] * len(ids)
                prediction["masks"] = merged_masks
                ids.insert(index, obj)
                if scores is not None:
                    scores.insert(index, score)
                    prediction["object_score_logits"] = scores
            decoded = prediction.get("decoded_object_ids")
            if decoded is not None and obj not in decoded:
                prediction["decoded_object_ids"] = [*decoded, obj]
            if obj in prediction.get("reused_object_ids", ()):
                reused = [other for other in prediction["reused_object_ids"] if other != obj]
                prediction["reused_object_ids"] = reused
                prediction["static_reuse"] = {**prediction["static_reuse"], "reused_ids": reused}
                prediction["static_reuse_trays"] = {other: tray for other, tray in
                                                    prediction.get("static_reuse_trays", {}).items() if other != obj}
                tray = prediction.get("trays", {}).get(obj)
                if tray is not None and tray.get("observation_kind") == "static_reuse":
                    prediction["trays"] = {other: value for other, value in prediction["trays"].items() if other != obj}
            return new_mask
        except Exception:
            if waking and obj in self.tracker.object_ids:
                self.tracker.sync_dormant_objects(excluded_rows | {obj})
            raise

    def _confirm_recovery(self, request, output):
        if self.tracker.source_frame != request["metadata"]["frame_index"] or request.get("prediction") is None:
            raise ValueError("Wait for matching normal-unit observations before confirming recovery")
        candidate = request["recovery_candidate"]
        self._check_candidate_scope(request, candidate)
        result = candidate.advance(request["frame"], request["metadata"]["frame_index"])
        mask = result["masks"][0]
        if not mask.any():
            raise ValueError("Candidate disappeared before confirmation. Retry on a visible target.")
        candidate._check()
        prompt = request.get("prompt") or {}
        normal_ids = prompt.get("normal_ids", [])
        normal_labels = prompt.get("normal_labels") or {}
        observation = request["prediction"]
        if normal_ids:
            mask = clip_recovery_mask(mask, zip(observation["object_ids"], observation["masks"]),
                                      normal_ids, normal_labels, overlap_limit=config.RECOVERY_OVERLAP_REJECT_RATIO)

        def mark_consumed():
            with self.decision_lock:
                candidate._check()
                if not self.target_current(request["recovery_unit_id"], request["target_revision"]):
                    raise ValueError("Recovery target changed before confirmation")
                output["recovery_consumed"] = True

        prediction = _recovery_prediction(observation)
        protected_ids = normal_ids if "normal_ids" in prompt else None
        self._merge_recovery_target(
            request, output, prediction, request["recovery_object_id"], mask, mark_consumed, protected_ids=protected_ids,
        )
        output["recovery_applied"] = True
        if not getattr(candidate, "owner_releases", False):
            candidate.release()
        return prediction

    def _run(self, request, output):
        started = perf_counter()
        kind = request["kind"]
        bind_cuda_device(self.predictor.device or self.tracker.device)
        try:
            if kind == "terrain_segment":
                points, labels, _, _ = request["prompt"]
                return self.predictor.segment_terrain_points(
                    request["frame"], points, labels, cache_key=self._frame_cache_key(request))
            if operation := self._MODEL_LIFECYCLE.get(kind):
                operation(self, request)
                output["runtime_diagnostics"] = self.last_diagnostics = self.diagnostics(request)
                return None
            if kind == "replace":
                old, new = _point_ids(self.prompts), _point_ids(request["clicks"])
                changed = [obj for obj in new if new[obj] != old.get(obj)]
                prediction = self.predictor.replace_initial_points(
                    request["frame"], request["clicks"], changed_ids=changed,
                    source_frame=request["metadata"]["frame_index"])
                self.prompts = deepcopy(request["clicks"])
                output["click_frames"] = {row["click_id"]: self.predictor.index for row in request["clicks"]}
            elif kind == "click":
                prompt = request["prompt"]
                prediction = self.predictor.click(request["frame"], prompt["point"],
                    object_id=prompt["object_id"], positive=prompt["positive"],
                    source_frame=request["metadata"]["frame_index"])
                self.prompts.append(deepcopy(prompt))
                if prediction is not None:
                    output["click_frames"] = {prompt["click_id"]: prediction["frame_idx"]}
            elif kind == "start_tracker":
                initial = request["prediction"]
                prediction = self.tracker.initialize(
                    request["frame"], initial["object_ids"], initial["masks"],
                    source_frame=request["metadata"]["frame_index"],
                    registration_homography=request["registration_homography"])
                self.predictor.reset()
                self.tracker_initialized = True
            elif kind == "recalibrate":
                backend = self.tracker.clone_detached()
                initial = request["prediction"]
                prediction = backend.initialize(
                    request["frame"], initial["object_ids"], initial["masks"],
                    source_frame=request["metadata"]["frame_index"], recoverable_ids=initial["recoverable_ids"],
                    registration_order=self.tracker.registration_order)
                output["new_backend"] = backend
            elif kind == "propagate":
                prediction = self._propagate(request, output)
            elif kind == "automatic_recovery":
                prediction = self._automatic_recovery(request, output)
            elif kind in ("recovery_seed", "recovery_seed_mask", "recovery_point", "recovery_advance"):
                candidate = request["recovery_candidate"]
                self._check_candidate_scope(request, candidate)
                source_frame = request["metadata"]["frame_index"]
                if kind == "recovery_seed":
                    return candidate.seed(self.predictor, self.tracker, request["frame"], request["prompt"]["point"], source_frame)
                if kind == "recovery_seed_mask":
                    return candidate.seed_mask(self.tracker, request["frame"], request["prompt"]["mask"], source_frame)
                if kind == "recovery_point":
                    return candidate.correct(request["frame"], request["prompt"]["point"], request["prompt"]["positive"], source_frame)
                return candidate.advance(request["frame"], source_frame)
            elif kind == "recovery_commit":
                prediction = self._confirm_recovery(request, output)
            elif kind == "trays":
                prediction = {**request["prediction"], "timings_seconds": {}}
            else:
                raise ValueError(f"Unknown SAM3 operation: {kind}")
            self.last_diagnostics = self.diagnostics(request)
            if kind in ("start_tracker", "recalibrate", "automatic_recovery", "recovery_commit") or (
                    kind == "propagate" and prediction is not None and prediction.get("frame_idx", 0) % 30 == 0):
                output["runtime_diagnostics"] = self.last_diagnostics
        except Exception:
            output["error_traceback"] = traceback.format_exc()
            output["runtime_diagnostics"] = self.last_diagnostics = self.diagnostics(request)
            raise
        if prediction is not None:
            prediction = dict(prediction)
            operation_finished = perf_counter()
            if kind not in ("propagate", "click", "replace"):
                from .tray_worker import update_trays
                prediction, output["tray_attempts"] = update_trays(
                    {**request, **output}, prediction, stability=self.tray_stability,
                    previous=request["previous_trays"] if kind == "start_tracker" else None)
            else:
                prediction.update(trays={}, tray_errors={}, geometry_pending=True)
            finished = perf_counter()
            prediction["timings_seconds"] = {**prediction.get("timings_seconds", {}),
                "worker_operation": operation_finished - started,
                "tray_fit": finished - operation_finished,
                "worker_total": finished - started}
            prediction["inference_seconds"] = finished - started
            metadata = request["metadata"]
            prediction.update(source_frame_index=metadata["frame_index"],
                              tracking_backend=self.tracker_name if kind in ("propagate", "start_tracker", "recalibrate", "recovery_commit", "automatic_recovery") else "sam3_registration",
                              observation_time_seconds=metadata.get("timestamp_seconds"),
                              task_submitted_at=request.get("submitted_at"), task_completed_at=finished)
        return prediction

    def _write_timing_record(self, request, prediction, error, *, started, finished):
        if self.timing_dir is None:
            return
        metadata = request["metadata"] or {}
        record = {"kind": request["kind"], "generation": request["generation"],
                  "calibration_version": metadata.get("calibration_version"),
                  "source_frame_index": metadata.get("frame_index"),
                  "observation_time_seconds": metadata.get("timestamp_seconds"),
                  "submitted_at": request.get("submitted_at", started), "started_at": started, "completed_at": finished,
                  "request_seconds": finished - started, "device": self.predictor.device,
                  "tracker": self.tracker_name, "error": error}
        if prediction is not None and request["kind"] != "terrain_segment":
            record.update(object_ids=prediction["object_ids"], timings_seconds=prediction.get("timings_seconds", {}),
                          tray_fit_stats=prediction.get("tray_fit_stats", {}),
                          timing_gpu_synchronized=prediction.get("timing_gpu_synchronized", False),
                          inference_call_count=prediction.get("inference_call_count"),
                          object_score_logits=prediction.get("object_score_logits"),
                          trays={key: {**{name: row.get(name) for name in
                                          ("method", "mask_fill", "mask_coverage", "edge_support",
                                           "corner_support", "acceptance")},
                                       "fit_frame_index": row.get("fit_sample", {}).get("frame_index"),
                                       "fit_method": row.get("fit_method", row["method"]),
                                       "reuse_check": row.get("reuse_check")}
                                 for key, row in prediction.get("trays", {}).items()})
            if request["kind"] == "propagate":
                if "memory_gate" in prediction:
                    record["memory_gate"] = prediction["memory_gate"]
                if "tray_core_guard" in prediction:
                    record["tray_core_guard"] = prediction["tray_core_guard"]
                record["decoded_object_ids"] = prediction.get("decoded_object_ids", prediction["object_ids"])
                if "static_reuse" in prediction:
                    record["static_reuse"] = prediction["static_reuse"]
                    record["pending_input_full_fallback"] = prediction.get("pending_input_full_fallback")
                    record["static_wake_reasons"] = request["static_wake_reasons"]
                if "stage_timings" in prediction:
                    record["stage_timings"] = prediction["stage_timings"]
            record["tray_attempts"] = {obj: {key: row.get(key) for key in
                ("attempted", "seconds", "error", "reuse_check", "area_prune_reason")} | {
                    "baseline_frame_index": (row.get("fit_sample") or {}).get("frame_index"),
                    "baseline_timestamp_seconds": (row.get("fit_sample") or {}).get("timestamp_seconds")}
                for obj, row in (request.get("tray_attempts") or {}).items()}
        if self.experimental_recovery and request["kind"] == "propagate":
            completed = request.get("active_propagated_object_ids")
            record.update(dormant_stop_propagation=self.dormant_stop_propagation,
                          excluded_dormant_object_ids=request.get("excluded_dormant_object_ids", ()),
                          attempted_object_ids=request.get("attempted_object_ids"),
                          active_propagated_object_ids=completed,
                          active_propagated_count=len(completed) if completed is not None else None,
                          main_propagate_seconds=request.get("main_propagate_seconds"))
            record["automatic_candidate_count"] = len({id(c) for c, _, _ in request.get("automatic_updates", ())})
        if request["kind"] == "automatic_recovery":
            record.update(automatic_applied=request.get("automatic_applied", []),
                          automatic_error=request.get("automatic_error"),
                          automatic_rows=[{key: row.get(key) for key in (
                              "unit_id", "reason", "top_two_margin", "overlap_limit", "candidate_original_area",
                              "candidate_union_overlap_pixels", "candidate_union_overlap_ratio",
                              "candidate_max_neighbor_ratio", "candidate_max_neighbor_id", "candidate_prompt_area",
                              "published_mask_area", "candidate_id", *AREA_DIAGNOSTICS,
                          )} for row in request.get("automatic_rows", [])])
        if request.get("recovery_memory_presence_preserved"):
            record["recovery_memory_presence_preserved"] = request["recovery_memory_presence_preserved"]
        with self._timing_lock:
            with (self.timing_dir / "observations.jsonl").open("a", encoding="utf-8") as stream:
                stream.write(json.dumps(record) + "\n")

    def record_direct_geometry(self, request, prediction, error=None):
        """Record directly-accepted TrayWorker geometry in --profile logs without blocking TaskWorker."""
        self._record_timing(request, prediction, error)

    def _record_timing(self, request, prediction, error, *, started=None):
        if self.timing_dir is None:
            return
        finished = perf_counter()
        try:
            if started is None:
                started = finished - float((prediction or {}).get("timings_seconds", {}).get("tray_fit", 0.0))
            self._write_timing_record(request, prediction, str(error) if error is not None else None,
                                      started=started, finished=finished)
        except Exception as failure:
            with self._timing_lock:
                if finished < self._next_timing_warning:
                    return
                self._next_timing_warning = finished + 60
            try:
                print(f"Timing record skipped: {failure}", file=sys.stderr, flush=True)
            except Exception:
                pass

    def _execute(self, inputs):
        # Even an exception after a consumed backend write must return its decision evidence.
        started, output = perf_counter(), {}
        prediction = error = None
        try:
            prediction = self._run(inputs, output)
        except Exception as failure:
            error = failure
        completed = MappingProxyType({**inputs, **output})
        self._record_timing(completed, prediction, error, started=started)
        return CompletedTask(completed, prediction, error)

    def target_current(self, unit_id, revision):
        return self.target_revisions.get(unit_id, 0) == revision

    def excluded_snapshot(self, dormant_ids=None):
        excluded = set(self._operator_excluded_snapshot()) if self._operator_excluded_snapshot is not None else set()
        if self.dormant_stop_propagation:
            excluded.update(self.dormant_snapshot() if dormant_ids is None else dormant_ids)
        return excluded

    def submit(self, task: TaskRequest):
        if self.busy:
            raise RuntimeError("A model request is already in flight")
        inputs = task.capture(self)
        self.future = self.executor.submit(self._execute, inputs)
        # Only the owner sees this overlay. T16 may retire geometry while propagation runs.
        self._overrides = {}
        self.request = ChainMap(self._overrides, inputs)

    def peek(self):
        """Inspect the serial slot without releasing it, including completed errors."""
        future = self.future
        if future is None or not future.done():
            return None
        if future.cancelled():
            return CompletedTask(self.request, None, CancelledError())
        result = future.result()
        if self._overrides:
            return result._replace(request=MappingProxyType({**result.request, **self._overrides}))
        return result

    def poll(self):
        result = self.peek()
        if result is not None:
            self.future = self.request = self._overrides = None
        return result

    def close(self):
        if self.future is not None:
            self.future.cancel()
        self.clear_terrain_session()
        self.executor.shutdown(wait=self.experimental_recovery)
