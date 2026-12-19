"""One match, independent of rendering and native event loops."""
from dataclasses import replace
from pathlib import Path
from time import perf_counter

from components.game_data import GameData
from components.registration import UnitRoster
from .config import DEFAULT_BOARD_SIZE_IN, DEFAULT_OUTPUT_DIR, DEFAULT_UNITS
from .session import MatchSession
from .registration_archive import archive_root, validate_archive_outputs
from .task_worker import default_timing_dir
from .scene_editing import SceneEditing
from .debug_capture import save_debug_capture
from .contracts import (command, CommandReceipt, FrameRef, MatchSnapshot, BoardSnapshot, CurrentSnapshot,
                        RosterSnapshot, RulesSnapshot, TrackingSnapshot, PixelCache, freeze, freeze_fields)


class MatchApplication:
    def __init__(self, video, *, units=None, registration_archive=None,
                 registration_source_proof=None, **options):
        if registration_archive is not None:
            output = options.get("output_dir")
            options["output_dir"] = DEFAULT_OUTPUT_DIR if output is None else Path(output).expanduser().resolve()
            timing = options.get("timing_dir")
            if timing is not None:
                options["timing_dir"] = Path(timing).expanduser().resolve()
            elif options.get("profile"):
                options["timing_dir"] = default_timing_dir()
            validate_archive_outputs(archive_root(registration_archive), options["output_dir"], options.get("timing_dir"))
        data = GameData()
        data.board.board_size_mm = tuple(value * 25.4 for value in DEFAULT_BOARD_SIZE_IN)
        if units is None or Path(units).resolve() == DEFAULT_UNITS:
            loaded = UnitRoster.load(DEFAULT_UNITS)
            data.units = loaded.with_list("A", loaded.payload, source=loaded.source)
        else:
            loaded = UnitRoster.load(units)
            data.units = UnitRoster.from_cli_catalog(loaded.payload, source=loaded.source)
        self._pixels = PixelCache()
        self._session = MatchSession(video, data, sample=self._sample_raw, **options)
        self.run_spec = self._session.run_spec
        self.registration = self._session.registration
        self.calibration = self._session.calibration
        self.recovery = self._session.recovery
        self.replay = self._session.replay
        self.what_if = self._session.what_if
        self.geometry = self._session.geometry
        self.scene_editing = SceneEditing(self._session, self.geometry)
        self._snapshot = self._snapshot_key = None
        self._snapshot_catalog_owner = self._snapshot_catalog = None
        self._revision = 0
        if registration_archive is not None:
            receipt = self.registration.load_archive(registration_archive, source_proof=registration_source_proof)
            if receipt.status == "rejected":
                self.close()
                raise ValueError(receipt.reason)

    def tick(self, now=None):
        if self._session.closed or self.debug_paused:
            return
        self._session.advance(now)
        replay_changed = self.replay.poll()
        what_if_changed = self.what_if.poll()
        geometry_changed = self.geometry.tick()
        if replay_changed or geometry_changed or what_if_changed:
            self._snapshot_key = None

    def frame_ref(self, metadata=None):
        session = self._session
        metadata = session.frame_metadata() if metadata is None else metadata
        return FrameRef(session.generation, metadata["frame_index"], metadata["timestamp_seconds"],
                        tuple(session.data.board.source_size), metadata.get("calibration_version", 0))

    def _pixel_scope(self):
        session = self._session
        return session.generation, session.data.board.calibration_version, session.closed

    def sample(self, reference):
        sample = self._sample_raw(reference)
        self._pixels.retain_sample(self._pixel_scope(), sample)
        return freeze(sample, self._pixels)

    def _sample_raw(self, reference):
        session = self._session
        if reference.generation != session.generation or reference.calibration_version != session.data.board.calibration_version:
            raise ValueError("The sampled frame belongs to an expired session or calibration.")
        shown = session.presented_frame
        if shown is not None and reference == self.frame_ref(shown["metadata"]):
            return shown
        if reference == self.frame_ref():
            return session.source_sample()
        raise ValueError("The sampled frame is no longer available; display a new frame before retrying.")

    def present(self, reference):
        # Re-presenting the same frame can replace its pixel storage.
        sample = self._session.source_sample() if reference == self.frame_ref() else self._sample_raw(reference)
        self._session.present(sample)
        self._pixels.retain_sample(self._pixel_scope(), sample)

    @command
    def start(self, overlay=None, now=None):
        session = self._session
        session.commands.require("start")
        deferred = session.defer_registration(lambda drain_time: self.start(overlay, now=drain_time), start=True)
        if deferred is not None:
            return deferred
        receipt = self.registration.finish_registration(overlay)
        if receipt.status != "accepted":
            return receipt
        return session.begin_playback(now)

    def snapshot(self):
        session, data = self._session, self._session.data
        worker = session.worker
        stage = ("recalibrate" if self.calibration.active else "playback" if session.playback_started
                 else "register" if data.board.homography is not None else "table")
        recovery = self.recovery
        reference_folder = data.reference_folder
        tray_status = session.tray_status()
        terrain = session.terrain_prompt.state
        can_use_sam = session.terrain_prompt.can_use_sam
        pixels = self._pixels
        pixel_revision = pixels.update(self._pixel_scope(), session.source.frame, data.current, terrain.mask)
        what_if = self.what_if.snapshot()
        key = (data.current.view_revision, pixel_revision, session.closed, session.generation,
               session.source.frame_index, stage, self.replay.active,
               what_if.session_id, what_if.scene_revision, what_if.query_revision,
               session.playing, session.pending_play, session.startup_ready, session.model_failed,
               reference_folder, tray_status, worker.tracker_initialized,
               session.load_progress, session.note, session.history_warning,
               self.registration.next_click_id, len(self.registration.clicks),
               tuple(sorted(self.registration.unconfirmed)), recovery.active, recovery.busy,
               recovery.candidate_generation, recovery.preview_revision, recovery.review_unit_id,
               recovery.note, tuple(recovery.labels()),
               terrain.prompt_revision, terrain.result_revision, can_use_sam, session.registration_finishing)
        if key == self._snapshot_key:
            return self._snapshot
        self._revision += 1
        board = freeze_fields(data.board, BoardSnapshot)
        current = freeze_fields(data.current, CurrentSnapshot, pixels)
        roster = data.units
        if roster is not self._snapshot_catalog_owner:
            # Catalog edits replace the roster. Instance bindings have their own lifetime.
            self._snapshot_catalog = freeze(roster.types), freeze(roster.payload)
            self._snapshot_catalog_owner = roster
        units = RosterSnapshot.from_roster(roster, catalog=self._snapshot_catalog)
        tracking = freeze({uid: freeze_fields(state, TrackingSnapshot) for uid, state in data.tracking.items()})
        mode = "what_if" if what_if.active else "replay" if self.replay.active else "live"
        self._snapshot = MatchSnapshot(
            self._revision, stage, mode, self.frame_ref(), freeze(session.source.frame, pixels),
            self.frame_ref(data.current.prediction_metadata) if data.current.prediction_metadata is not None else None,
            board, current, units, RulesSnapshot(freeze(data.rules.fronts), freeze(data.rules.terrain), data.rules.track_facing), tracking,
            reference_folder, session.playing, session.pending_play, reference_folder is not None,
            session.startup_ready, session.model_failed, worker.tracker_name, worker.tracker_initialized,
            freeze(session.load_progress),
            session.inference_fps, session.history_warning, tray_status, session.note, freeze(self.registration.clicks),
            recovery.snapshot(),
            registration_unconfirmed=freeze(sorted(self.registration.unconfirmed & data.units.bindings.keys())),
            terrain_prompt=replace(terrain, mask=freeze(terrain.mask, pixels), can_use_sam=can_use_sam),
            registration_finishing=session.registration_finishing, closed=session.closed, what_if=what_if)
        self._snapshot_key = key
        return self._snapshot

    @property
    def debug_paused(self):
        return self._session.debug_paused

    @command
    def pause_debug(self):
        self._session.pause_debug()

    @command
    def save_debug(self):
        self._session.commands.require("debug_action")
        state = self.snapshot()
        if state.reference_folder is None:
            raise ValueError("The current match has no completed registration.")
        output = self._session.output_dir.resolve()
        debug_root = DEFAULT_OUTPUT_DIR.parent / "debug" if output == DEFAULT_OUTPUT_DIR else output / "debug"
        instance = Path(state.reference_folder).name.removeprefix("frame_")
        return save_debug_capture(state, self._session.source.metadata(), debug_root / f"instance_{instance}")

    @command
    def resume_debug(self):
        self._session.resume_debug()

    @command
    def reset(self):
        self._session.commands.require("reset")
        replacement_roster = self._session.data.units.normalized_for_registration()
        self.replay.clear()
        self.geometry.clear()
        self.calibration.cancel_recalibration()
        self._session.reset()
        self.registration._clear_drafts(replacement_roster)
        self._session.configure_trays()
        self._session.schedule()

    @command
    def close(self):
        if self._session.closed:
            return self._session.close()
        self.calibration.cancel_recalibration()
        self.calibration.close()
        self._session.close()
