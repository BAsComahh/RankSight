"""Bounded CPU tray fitting; model work remains on TaskWorker's serial queue."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from time import perf_counter

from components.boundary_detection.tray.batch import fit_registered_trays


def build_tray_context(board, roster):
    sizes = {}
    for obj, uid in roster.bindings.items():
        dimension = roster.types[roster.units[uid]["type_id"]].get("dimension", {})
        if "width_mm" in dimension and "depth_mm" in dimension:
            sizes[obj] = (dimension["width_mm"], dimension["depth_mm"])
    return {"image_to_plane": board.image_to_plane, "sizes": sizes}


def _genuine_baselines(trays):
    if not trays or not any(row.get("observation_kind") == "static_reuse" for row in trays.values()):
        return trays
    result = dict(trays)
    for obj, row in trays.items():
        if row.get("observation_kind") == "static_reuse":
            result[obj] = {
                **{k: v for k, v in row.items() if k not in ("static_reuse", "observation_kind", "baseline_tray_source",
                      "source_observation_frame_index", "source_observation_timestamp_seconds")},
                "tray_source": row.get("baseline_tray_source"),
                "method": "stable_reuse" if row.get("baseline_tray_source") == "stable_reuse" else row["fit_method"],
                "observation_frame_index": row["source_observation_frame_index"],
                "timestamp_seconds": row["source_observation_timestamp_seconds"],
            }
    return result


def tray_fit_stats(trays, errors, attempts):
    stats = dict(reused=sum(row["method"] == "stable_reuse" for row in trays.values()),
                 refitted=sum(row["attempted"] for row in attempts.values()), unavailable=len(errors),
                 retry_wait=sum(not row["attempted"] and "corners_image" not in row for row in attempts.values()))
    static = sum(row.get("observation_kind") == "static_reuse" for row in trays.values())
    if static:
        stats["static_reused"] = static
    return stats


def update_trays(request, prediction, *, stability, previous=None):
    """Fit requested IDs and merge their results, shared by registration and Live."""
    prediction = {**prediction, "geometry_pending": False}
    context, kind = request["tray_context"], request["kind"]
    metadata = request["metadata"]
    if context is None:
        prediction.update(trays={}, tray_errors={}, tray_fit_stats={})
        return prediction, {}
    corrected = (request.get("automatic_applied", []) if kind == "automatic_recovery" else
                 [request["recovery_object_id"]] if kind == "recovery_commit" else [])
    targets = corrected if corrected else request.get("tray_ids")
    target = prediction
    reused = {} if kind == "trays" else (request.get("reused_trays") or prediction.get("static_reuse_trays") or {})
    reused = {obj: tray for obj, tray in reused.items() if obj not in corrected}
    # Invalidation can remove a reuse tray while keeping the frozen mask visible.
    undecoded = (set(prediction["object_ids"]) - set(prediction["decoded_object_ids"])
                 if "decoded_object_ids" in prediction else set())
    normal_trays, normal_errors, attempts = {}, {}, {}
    old = request.get("prediction") or {}
    if corrected:
        if old.get("geometry_metadata", {}).get("frame_index") != request["metadata"]["frame_index"]:
            # A scoped mask commit still needs a common geometry frame for the other units.
            normal = [i for i, obj in enumerate(prediction["object_ids"]) if obj not in corrected and obj not in reused
                      and obj not in undecoded
                      and obj not in old.get("unavailable_ids", ()) and obj not in old.get("inactive_ids", ())]
            batch = {"object_ids": [prediction["object_ids"][i] for i in normal], "masks": prediction["masks"][normal]}
            baselines = {**old.get("trays", {}), **request.get("previous_trays", {})}
            normal_trays, normal_errors = fit_registered_trays(request["frame"], batch, context,
                previous=_genuine_baselines(baselines), reuse_stable=True,
                stability=stability, source_frame=metadata["frame_index"], source_time=metadata.get("timestamp_seconds"),
                attempts=attempts)
            old = {**old, "trays": normal_trays, "tray_errors": normal_errors}
    excluded = (set(prediction.get("unavailable_ids", ())) | set(prediction.get("inactive_ids", ()))) - set(corrected)
    excluded.update(undecoded - reused.keys())
    if targets is not None or excluded or reused:
        selected = [i for i, obj in enumerate(prediction["object_ids"])
                    if obj not in excluded and obj not in reused and (targets is None or obj in targets)]
        target = {"object_ids": [prediction["object_ids"][i] for i in selected], "masks": prediction["masks"][selected]}
    trays, errors = {}, {}
    if not reused or target["object_ids"]:
        trays, errors = fit_registered_trays(request["frame"], target, context,
            previous=_genuine_baselines(previous), reuse_stable=True,
            stability=stability, source_frame=metadata["frame_index"], source_time=metadata.get("timestamp_seconds"),
            attempts=attempts)
    if targets is not None:
        prediction["trays"] = {**{obj: tray for obj, tray in old.get("trays", {}).items() if obj not in targets}, **trays}
        prediction["tray_errors"] = {**{obj: error for obj, error in old.get("tray_errors", {}).items() if obj not in targets}, **errors}
    else:
        prediction.update(trays=trays, tray_errors=errors)
    if reused:
        for obj, tray in reused.items():
            if obj in excluded:
                continue
            prediction["trays"][obj] = {
                **deepcopy(tray), "fit_method": tray.get("fit_method", tray["method"]),
                "source_observation_frame_index": tray.get("source_observation_frame_index", tray["observation_frame_index"]),
                "source_observation_timestamp_seconds": tray.get("source_observation_timestamp_seconds", tray.get("timestamp_seconds")),
                "observation_frame_index": metadata["frame_index"], "timestamp_seconds": metadata["timestamp_seconds"],
                "baseline_tray_source": tray.get("baseline_tray_source", tray.get("tray_source")),
                "tray_source": "static_reuse", "needs_review": tray.get("needs_review"),
                "method": "static_reuse", "static_reuse": True, "observation_kind": "static_reuse",
            }
            prediction["tray_errors"].pop(obj, None)
    measured = {**normal_trays, **trays}
    if reused:
        measured.update((obj, prediction["trays"][obj]) for obj in reused if obj not in excluded)
    prediction["tray_fit_stats"] = tray_fit_stats(measured, {**normal_errors, **errors}, attempts)
    return prediction, attempts


class TrayWorker:
    """One running batch and one replaceable latest batch, committed by the owner."""
    def __init__(self, stability, *, on_drop=None):
        self.stability = stability
        self.on_drop = on_drop
        self.executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="tray-fit")
        self.future = self.request = self.pending = self.awaiting = None
        self.epoch = 0
        self.attempts = {}

    @property
    def busy(self):
        return self.future is not None or self.pending is not None or self.awaiting is not None

    def has_live_frame(self, generation, calibration_version, frame_index):
        return any(batch is not None and batch["kind"] == "live_trays" and batch["tray_epoch"] == self.epoch
                   and batch["generation"] == generation
                   and batch["metadata"].get("calibration_version") == calibration_version
                   and batch["metadata"]["frame_index"] == frame_index
                   for batch in (self.request, self.pending, self.awaiting))

    def invalidate(self):
        if self.on_drop is not None:
            for request in (self.request, self.pending, self.awaiting):
                if request is not None and request["tray_epoch"] == self.epoch:
                    self.on_drop(request)
        self.epoch += 1
        self.pending = self.awaiting = None
        self.attempts.clear()

    def offer(self, request, prediction, tracking, *, tray_versions, static_reuse_epochs=None, static_wake_reasons=None,
              static_clipped_ids=(), reused_trays=None):
        if self.pending is not None and self.on_drop is not None:
            self.on_drop(self.pending)
        self.pending = {**{key: request[key] for key in ("frame", "metadata", "raw_frame", "generation")},
                        "kind": "live_trays", "prediction": dict(prediction),
                        "tray_context": deepcopy(request["tray_context"]), "tray_epoch": self.epoch,
                        "tray_versions": {obj: tray_versions.get(obj, 0) for obj in prediction["object_ids"]},
                        "tracking": deepcopy(tracking), "static_reuse_epochs": dict(static_reuse_epochs or {}),
                        "static_wake_reasons": dict(static_wake_reasons or {}),
                        "static_clipped_ids": tuple(static_clipped_ids), "reused_trays": deepcopy(reused_trays)}

    def start(self, previous):
        if self.future is not None or self.awaiting is not None or self.pending is None:
            return
        request, self.pending = self.pending, None
        excluded = set(request["prediction"].get("unavailable_ids", ())) | set(request["prediction"].get("inactive_ids", ()))
        prior = {obj: row for obj, row in {**previous, **self.attempts}.items() if obj not in excluded}
        self.request = request
        self.future = self.executor.submit(self._fit, request, prior)

    def _fit(self, request, previous):
        started = perf_counter()
        prediction, attempts = update_trays(request, request["prediction"], stability=self.stability, previous=previous)
        prediction["timings_seconds"] = {**prediction.get("timings_seconds", {}), "tray_fit": perf_counter() - started}
        return prediction, attempts

    def take_ready(self):
        """Return a completed request with its prediction or batch exception."""
        if self.future is None or not self.future.done():
            return None
        future, request = self.future, self.request
        self.future = self.request = None
        if request["tray_epoch"] != self.epoch:
            if self.on_drop is not None:
                self.on_drop(request)
            return None
        self.awaiting = request
        try:
            prediction, request["tray_attempts"] = future.result()
        except Exception as error:
            return request, None, error
        return request, prediction, None

    def accept(self, request, *, valid=True):
        if self.awaiting is not request or request["tray_epoch"] != self.epoch:
            return False
        self.awaiting = None
        if valid:
            self.attempts.update(request.get("tray_attempts", {}))
        return valid

    def close(self):
        self.invalidate()
        self.executor.shutdown(wait=False, cancel_futures=True)
