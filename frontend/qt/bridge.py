"""Qt registration and Live inputs; business facts stay in application."""
from collections import Counter
from pathlib import Path
import re

import cv2
import numpy as np
from PySide6.QtCore import QObject, Property, QUrl, Signal, Slot

from application.contracts import CommandReceipt
from components.game_rules.scene import OBSTACLE_HEIGHT
from components.homography import transform_points
from components.homography.geometry import order_corners
from frontend.presentation import live_units, live_units_key
from frontend.shared.layers import clear_targets, focus_units
from .board import BoardImages, BoardRenderer, clamped_rectangle
from .live import HUD_MENU, LiveSelection, MOVE_ORDERS
from .match_clock import MatchClock
from .telestration import TelestrationState
from .workflows import Workflows
from .what_if_view import WhatIfSelection


# Strip known path-bearing clauses first (handles relative paths and filenames
# with spaces/dots like "outputs\trial\frame_..." or OneDrive folders), then
# strip any remaining embedded local paths without touching UI slashes like
# "TL / TR" or "Clear / Retry".
_KNOWN_PATH_CLAUSES = (
    (re.compile(r"\s*\bNew run:\s*.+$", re.IGNORECASE), ""),
    (re.compile(r"\bRegistration already saved:\s*.+$", re.IGNORECASE), "Registration already saved."),
    (re.compile(r"\b(Registration complete; final references saved\. Space plays\.)\s+.+$", re.IGNORECASE), r"\1"),
    (re.compile(r"\bSaved snapshot:\s*.+$", re.IGNORECASE), "Saved snapshot."),
    (re.compile(r"\bSaved to\s+.+$", re.IGNORECASE), "Saved."),
    (re.compile(r"\bExpected a PDF file:\s*.+$", re.IGNORECASE), "Expected a PDF file."),
    (re.compile(r"\b(Invalid unit JSON:)\s+.+?:\s+(.+)$", re.IGNORECASE), r"\1 \2"),
    (re.compile(r"\b(Invalid offline sample)\s+.+?:\s+(.+)$", re.IGNORECASE), r"\1: \2"),
)
_QUOTED_PATH = re.compile(
    r"""(?P<quote>["'])"""
    r"(?:[a-z]:[\\/]|\\\\[^\\/\s]+[\\/]|/(?:[^/\s\"']+/)*[^/\s\"']+(?:/[^/\s\"']*|\.[a-z0-9]{1,8}))"
    r"[^\"']*(?P=quote)",
    re.IGNORECASE,
)
_WIN_DIR_SEG = r"[^\s\\/:;|\"'\n](?:[^\\/:;|\"'\n]*[^\s\\/:;|\"'\n])?[\\/]"
_POSIX_DIR_SEG = r"[^\s/\\:;|\"'\n](?:[^/\\:;|\"'\n]*[^\s/\\:;|\"'\n])?/"
_UNQUOTED_PATH = re.compile(
    r"(?<!\S)(?:"
    rf"(?:[a-z]:[\\/]|\\\\[^\\/\s]+[\\/])(?:{_WIN_DIR_SEG})*[^\s\\/:;|\"'\n]+"
    rf"|/(?:{_POSIX_DIR_SEG})+[^\s/\\:;|\"'\n]+"
    r"|/[a-z0-9._-]+\.[a-z0-9]{1,8}(?=[\s:;.,|)\]\n]|$)"
    r")",
    re.IGNORECASE,
)


def note_summary(note):
    """Keep actionable clauses and leave local paths in the full tooltip."""
    text = note
    for pattern, replacement in _KNOWN_PATH_CLAUSES:
        text = pattern.sub(replacement, text)
    text = _QUOTED_PATH.sub("", text)
    text = _UNQUOTED_PATH.sub("", text)
    text = re.sub(r" +", " ", text)
    text = re.sub(r"\s+([.;:])", r"\1", text)
    text = re.sub(r"^[.;:\s]+", "", text).strip(" \n|;:")
    text = re.sub(r"(\d+ saved masks)\. Preparing tracking; Start video when ready\.", r"\1 · Preparing tracking", text)
    if text.startswith("Imported list "):
        text = re.sub(r" Tray sizes filled: \d+/\d+; check unit-specific base sizes\.", "", text)
        if "Tray sizes filled:" in note and "sizes unavailable" not in note:
            text += " Check base sizes."
        text = text.replace(" sizes unavailable; check the unit profiles or import a catalog with explicit sizes.",
                            " tray sizes unavailable.")
        text = text.replace(" masks from the replaced list.", " masks.")
    return text or "See details"


class MatchBridge(QObject):
    changed = Signal()
    uiStateChanged = Signal()
    videoChanged = Signal()
    overlayChanged = Signal()
    interactiveChanged = Signal()
    telemetryChanged = Signal()
    uncertaintyChanged = Signal()
    catalogChanged = Signal()
    catalogProgressChanged = Signal()
    badgesChanged = Signal()
    consoleChanged = Signal()
    movePreviewChanged = Signal()
    audienceOpenChanged = Signal()
    audienceChanged = Signal()
    audienceBadgesChanged = Signal()

    def __init__(self, match, parent=None):
        super().__init__(parent)
        self.match = match
        self.images = BoardImages()
        self.renderer = BoardRenderer()
        self._audience_open = False
        self._audience = {}
        self._audience_viewport = self._audience_scope = None
        self._audience_active = set()
        self._audience_revisions = dict(videoRevision=0, overlayRevision=0, interactiveRevision=0)
        self.live = LiveSelection(match)
        self.sandbox = None
        self._sandbox_size = None
        self._sandbox_overlays = None
        self.selected = 1
        self._last_bound = None
        self._edit_existing = False
        self._hover_object_id = None
        self.mode = "Points"
        self._manual_vertices = []
        self.show_masks = True
        self.show_trays = True
        self.show_labels = True
        self.show_terrain = True
        self._saved_overlays = None
        self._saved_replay_overlays = None
        self.table_mode = "detecting"
        self.corners, self.corner_points = None, []
        self.corner_method = "lsd"
        self.notice = ""
        self._feedback = None
        self._view = {}
        self._ui_state = {}
        self._video = {}
        self._overlay = {}
        self._interactive = {}
        self._telemetry = {}
        self._console_key = None
        self._registration_key = None
        self._console = {}
        self._move_cursor = self._preview_key = None
        self._move_preview = {}
        root = Path(__file__).resolve().parents[2]
        self._inputs_folder = QUrl.fromLocalFile(str(root / "inputs")).toString()
        self._archives_folder = QUrl.fromLocalFile(str(root / "outputs/sam3_registration")).toString()
        self._catalog_types = self._catalog_entries = None
        self._progress_key = None
        self._catalog_a = []
        self._catalog_b = []
        self._catalog_key = None
        self._catalog_progress = {}
        self._badges = []
        self._uncertainty_key = None
        self._uncertainty = dict(rowsA=[], rowsB=[], removedRows=[], removedCount=0, totalCount=0, generation=-1)
        self._shown = self._video_key = self._published_key = None
        self._image_revision = 0
        self._overlay_revision = 0
        self._interactive_revision = 0
        self._has_overlay = False
        self._has_interactive = False
        self._local_revision = 0
        self.offline = getattr(match, "offline", False)
        self._snapshot = match.snapshot()
        self.clock = MatchClock(match, self._after_tick, self._shutdown_display, self)
        self.timer = self.clock.timer
        self.flow = Workflows(match, self.live, host=self, parent=self)
        self._telestration = TelestrationState(self)
        self.detectCorners()
        self._publish()
        self.timer.start()

    @Property(QObject, constant=True)
    def telestration(self):
        return self._telestration

    @Property(str, constant=True)
    def obstacleHeight(self):
        return f"{OBSTACLE_HEIGHT:g}"

    @Property("QVariantMap", constant=True)
    def hudMenu(self):
        return HUD_MENU

    @Property("QVariantMap", notify=uiStateChanged)
    def uiState(self):
        return self._ui_state

    @Property("QVariantMap", notify=videoChanged)
    def video(self):
        return self._video

    @Property("QVariantMap", notify=overlayChanged)
    def overlay(self):
        return self._overlay

    @Property("QVariantMap", notify=interactiveChanged)
    def interactive(self):
        return self._interactive

    @Property("QVariantMap", notify=telemetryChanged)
    def telemetry(self):
        return self._telemetry

    @Property("QVariantMap", notify=changed)
    def state(self):
        return self._view

    @Property("QVariantMap", notify=consoleChanged)
    def console(self):
        return self._console

    @Property("QVariantMap", notify=movePreviewChanged)
    def movePreview(self):
        return self._move_preview

    def _sync_move_preview(self, pending=None):
        state = self._snapshot
        if (self.closed or self.offline or self.live.tool != "move" or self.live.facing is None
                or self.flow.kind(state) != "live" or state.stage != "playback"):
            self._move_cursor = None
        queries = self.match.geometry
        key = None
        if self._move_cursor is not None and queries.result_current(state):
            key = (self._move_cursor, id(queries.result_request), id(queries.result), queries.epoch)
        if key == self._preview_key:
            return
        self._preview_key = key
        preview = self.live.move_preview(state, *self._move_cursor) if key else {}
        if preview != self._move_preview:
            self._move_preview = preview
            if pending is None:
                self.movePreviewChanged.emit()
            else:
                pending.append(self.movePreviewChanged)

    @Slot(float, float)
    def hoverMove(self, x, y):
        if self.sandbox:
            self.sandboxPointer("move", x, y, False)
            return
        self._move_cursor = (x, y)
        self._sync_move_preview()

    @Slot()
    def clearMoveHover(self):
        if self.sandbox:
            if not self.closed and self.sandbox.hover(None):
                self.publish_local_change()
            return
        self._move_cursor = None
        self._sync_move_preview()

    @Property("QVariantList", notify=catalogChanged)
    def catalogA(self):
        return self._catalog_a

    @Property("QVariantList", notify=catalogChanged)
    def catalogB(self):
        return self._catalog_b

    @Property("QVariantMap", notify=catalogProgressChanged)
    def catalogProgress(self):
        return self._catalog_progress

    @Property("QVariantList", constant=True)
    def moveOrders(self):
        return [dict(id=key, label=label) for key, label in MOVE_ORDERS]

    @Property("QVariantMap", notify=uncertaintyChanged)
    def uncertainty(self):
        return self._uncertainty

    @Property("QVariantList", notify=badgesChanged)
    def badges(self):
        return self._badges

    @Slot()
    def advance(self):
        self.clock.advance()

    def _after_tick(self):
        result = None if self.offline else self.match.calibration.take_detected_corners()
        if result is not None and self.table_mode == "detecting" and self.match.snapshot().stage == "table":
            found = result.value if result.status == "accepted" else {"success": False}
            self.corners = found["corners"] if found["success"] else None
            self.table_mode = "review" if self.corners else "manual"
            self.notice = ("Check TL / TR / BR / BL before continuing." if self.corners else
                           "Automatic table boundary detection failed. Click four table corners manually.")
            self._local_revision += 1
        self._publish()

    def _publish(self):
        state = self.match.snapshot()
        in_sandbox = not self.offline and state.mode == "what_if"
        if in_sandbox:
            if self.sandbox is None or self.sandbox.scene.session_id != state.what_if.session_id:
                if self.sandbox is None:
                    self._live_flags = self.show_trays, self.show_labels, self.show_terrain
                    width, height = self.live.viewport_size or (820, 540)
                    self._sandbox_size = max(64, round(width)), max(64, round(height))
                self.sandbox = WhatIfSelection(self.match)
                self._sandbox_overlays = None
                self.show_trays = self.show_labels = self.show_terrain = True
                self.renderer.suspend_overlay()
            self.sandbox.sync(state.what_if, self._sandbox_size)
        else:
            if self.sandbox:
                self.sandbox = None
                self.show_trays, self.show_labels, self.show_terrain = self._live_flags
                # Both renderers publish into the same provider slots.
                self.renderer._overlay_key = self.renderer.interactive.key = None
                self._move_cursor = None
                # Force retirement of any sandbox witness in the atomic signal batch.
                self._preview_key = ()
            self.live.sync(state)
        calibration = self.match.calibration.status if state.stage == "recalibrate" else None
        key = (state.revision, self._local_revision, calibration)
        live_overlay_ready = self.renderer.overlay_ready and self.flow.kind(state) not in ("replay", "what_if")
        if key == self._published_key and not live_overlay_ready:
            return
        self._snapshot = state
        self._published_key = key
        pending = self.flow.publish(state, calibration)
        if not self.offline and not in_sandbox and (units_key := live_units_key(state)) != self._uncertainty_key:
            self._uncertainty_key = units_key
            if (uncertainty := live_units(state)) != self._uncertainty:
                self._uncertainty = uncertainty
                pending.append(self.uncertaintyChanged)
        flow_kind = self.flow.kind(state)
        self._stage_display(state, flow_kind, pending)
        if not in_sandbox or self._registration_key is None:
            self._stage_catalog(state, pending)
        console_key = self.sandbox.data_key() if in_sandbox else self.live.data_key(state)
        if console_key != self._console_key:
            self._console_key = console_key
            console = self.sandbox.data() if in_sandbox else self.live.data(state)
            if console != self._console:
                self._console = console
                pending.append(self.consoleChanged)

        self._stage_audience(state, flow_kind, pending)
        ui_state, telemetry = self._controls(state, flow_kind, calibration)
        video = dict(imageRevision=self._image_revision, imageWidth=self._display_size[0],
                     imageHeight=self._display_size[1])
        overlay = dict(overlayRevision=self._overlay_revision, hasOverlay=self._has_overlay)
        interactive = dict(interactiveRevision=self._interactive_revision, hasInteractive=self._has_interactive)

        # All getters, including the compatibility map, must agree before a QML
        # layout change can call setViewportSize() and publish again.
        self._view = {**ui_state, **telemetry, **video, **overlay, **interactive}
        if ui_state != self._ui_state:
            self._ui_state = ui_state
            pending.append(self.uiStateChanged)
        if video != self._video:
            self._video = video
            pending.append(self.videoChanged)
        if overlay != self._overlay:
            self._overlay = overlay
            pending.append(self.overlayChanged)
        if interactive != self._interactive:
            self._interactive = interactive
            pending.append(self.interactiveChanged)
        if telemetry != self._telemetry:
            self._telemetry = telemetry
            pending.append(self.telemetryChanged)
        if in_sandbox:
            if self._move_preview != self.sandbox.move_preview:
                self._move_preview = self.sandbox.move_preview
                pending.append(self.movePreviewChanged)
        else:
            self._sync_move_preview(pending)
        self._sync_telestration(state, flow_kind)
        for signal in pending:
            signal.emit()
        self.changed.emit()

    def _sync_telestration(self, state, kind):
        flow = self.flow.state
        allowed = (state.stage == "playback" and kind in ("live", "replay", "what_if")
                   and not flow["profileOpen"])
        step = None
        if kind == "replay":
            replay = self.match.replay
            # Refresh can retain a visible event while its ordinal changes.
            allowed = allowed and replay.scene is not None
            if replay.steps:
                step = 0 if replay.selected == 0 else replay.steps[replay.selected]["event_id"]
        session = state.what_if.session_id if kind == "what_if" else None
        key = self.offline, state.source_ref.generation, kind, step, session
        rect = self.sandbox.renderer.normalized_board_rect if self.sandbox else (0., 0., 1., 1.)
        self.telestration.sync_context(key, allowed, rect)

    def _stage_catalog(self, state, pending):
        if state.units.types is not self._catalog_types or state.units.registration_entries != self._catalog_entries:
            self._catalog_entries = state.units.registration_entries
            self._catalog_types = state.units.types
            self._progress_key = None
            rows = []
            for type_id, entry_id in state.units.registration_entries:
                row = self._catalog_types[type_id]
                title = row.get("unit_name") or row.get("name") or row.get("classification") or type_id
                subtitle = row.get("classification") or row.get("formation") or ""
                points = row.get("attributes", {}).get("points") if entry_id else None
                rows.append(dict(id=type_id, entryId=entry_id, cardKey=entry_id or type_id,
                                 idBadge=type_id if row.get("list_id") else "", side=row.get("list_id", "A"),
                                 title=title, subtitle=subtitle if subtitle != title else "",
                                 pointsLabel=f"{points} pts" if type(points) is int else ""))
            if rows != self._catalog_key:
                self._catalog_a = [row for row in rows if row["side"] == "A"]
                self._catalog_b = [row for row in rows if row["side"] == "B"]
                self._catalog_key = rows
                pending.append(self.catalogChanged)

        prediction = state.current.prediction
        unconfirmed_ids = set(state.registration_unconfirmed)
        if state.stage == "register":
            entries = tuple((obj, uid, state.units.units[uid]["type_id"], state.units.units[uid].get("source_entry_id"))
                            for obj, uid in state.units.bindings.items())
            progress_key = (entries, state.registration_unconfirmed)
            if progress_key != self._progress_key:
                self._progress_key = progress_key
                type_card_counts = Counter(key for key, _ in self._catalog_entries)
                cards = {(key, entry): entry or key for key, entry in self._catalog_entries}
                single = {key: card for (key, _), card in cards.items() if type_card_counts[key] == 1}
                progress = {}
                for object_id, unit_id, type_id, entry_id in entries:
                    # An old grouped binding without a source row cannot identify a specific card.
                    card_key = cards.get((type_id, entry_id)) if entry_id else single.get(type_id)
                    if card_key is None:
                        continue
                    item = progress.setdefault(card_key, dict(ids=[], maskIds=[], unconfirmed=False))
                    item["ids"].append(unit_id)
                    item["maskIds"].append(object_id)
                    item["unconfirmed"] |= object_id in unconfirmed_ids
                for (type_id, _), card_key in cards.items():
                    if card_key not in progress:
                        continue
                    item = progress[card_key]
                    item["assigned"] = (item["ids"] == [type_id] and type_card_counts[type_id] == 1
                                        and bool(self._catalog_types[type_id].get("list_id")))
                    if item["assigned"]:
                        status = "Re-confirm" if item["unconfirmed"] else "Assigned"
                        item["label"] = f"{status} · M{item['maskIds'][0]}"
                    else:
                        item["label"] = ("Re-confirm " if item["unconfirmed"] else "") + ", ".join(item["ids"])
                if progress != self._catalog_progress:
                    self._catalog_progress = progress
                    pending.append(self.catalogProgressChanged)
        registration_key = (state.source_ref.generation, state.current.view_revision,
                            tuple((prediction or {}).get("object_ids", ())),
                            tuple(state.units.bindings.items()), state.registration_unconfirmed)
        if registration_key != self._registration_key:
            self._registration_key = registration_key
            self._object_ids = set((prediction or {}).get("object_ids", ()))
            masks_list = zip(prediction["object_ids"], prediction["masks"]) if prediction is not None else ()
            self._unassigned = [
                dict(id=int(obj), label=f"Mask {obj}" if mask.any() else f"Mask {obj} (empty)")
                for obj, mask in masks_list if obj not in state.units.bindings
            ]
            self._unconfirmed = [
                dict(id=int(obj), label=f"{state.units.bindings[obj]} · Mask {obj}")
                for obj in sorted(unconfirmed_ids & state.units.bindings.keys()) if obj in self._object_ids
            ]

    def _controls(self, state, flow_kind, calibration):
        prediction = state.current.prediction
        object_ids = self._object_ids
        selected_unit = state.units.bindings.get(self.selected)
        progress = state.load_progress
        model_label = (progress[0] if progress else "Model ready" if state.startup_ready else "Preparing model")
        if self.offline:
            model_label = "Offline · read-only"
        elif state.model_failed:
            model_label = "Model error · reset to retry"
        observation = state.observation_ref
        geometry = (prediction or {}).get("geometry_metadata")
        editable = state.registration_editable
        terrain_active = editable and flow_kind == "terrain"
        calibration_error = calibration["error"] if calibration else None
        ui_state = dict(
            stage=state.stage,
            offline=self.offline,
            offlinePlaying=self.offline and state.playing,
            offlineSpeed=self.match.speed if self.offline else 1.0,
            offlineSpeeds=list(self.match.speeds) if self.offline else [],
            offlineDuration=self.match.duration if self.offline else 0,
            locked=state.registration_locked,
            registrationFinishing=state.registration_finishing,
            editable=editable,
            ready=state.startup_ready and not state.model_failed,
            mode=self.mode,
            manualVertices=self._manual_vertices.copy(),
            selected=self.selected,
            recoveryBadgeId=self.flow.recovery_badge_id,
            hoverObjectId=self._hover_object_id if (editable and not terrain_active and self._hover_object_id in object_ids) else -1,
            selectedLabel=selected_unit or f"Mask {self.selected}",
            hasSelection=self.selected in object_ids,
            replacingBound=bool(editable and selected_unit is not None and self.selected in object_ids),
            canFront=bool(editable and not terrain_active and selected_unit and prediction is not None and
                          self.selected in prediction.get("trays", {})),
            assigned=len(state.units.bindings),
            total=len(object_ids),
            unassigned=self._unassigned,
            unconfirmed=self._unconfirmed,
            undo=(self.flow.terrain_point_count(state) > 0 if terrain_active else
                  not self.offline and (bool(self._manual_vertices) or self.match.registration.can_undo)),
            tableMode=self.table_mode,
            cornerCount=len(self.corner_points),
            canConfirmCorners=self.corners is not None,
            boardWidth=f"{state.board.board_size_mm[0] / 25.4:g}",
            boardDepth=f"{state.board.board_size_mm[1] / 25.4:g}",
            modelLabel=model_label,
            loading=not state.startup_ready and not state.model_failed,
            progress=(progress[1] / progress[2] if progress and progress[1] is not None and progress[2] else -1),
            pendingPlay=state.pending_play,
            canRecover=(not self.offline and state.tracker_initialized
                        and state.registration_locked and not state.model_failed),
            masks=self.show_masks,
            trays=self.show_trays,
            labels=self.show_labels,
            terrain=self.show_terrain,
            anyOverlay=bool(
                (self.show_trays or self.show_labels) if flow_kind == "replay"
                else (self.show_masks or self.show_trays or self.show_labels or self.show_terrain)
            ),
            terrainCount=len(state.rules.terrain),
            inputsFolder=self._inputs_folder,
            archivesFolder=self._archives_folder,
        )
        note = self.notice or calibration_error or self.display_note(state)
        telemetry = dict(
            offlinePosition=self.match.offline_position if self.offline else 0,
            offlineObservation=state.note if self.offline else "",
            note=note, noteSummary=note_summary(note),
            noticeError=bool(self.notice or calibration_error),
            historyWarning=state.history_warning or "",
            sourceTime=f"{state.source_ref.timestamp_seconds:.2f}",
            observationTime=f"{observation.timestamp_seconds:.2f}" if observation else "—",
            geometryTime=f"{geometry['timestamp_seconds']:.2f}" if geometry else "—",
        )
        if self.sandbox:
            ui_state.update(sandbox=self.sandbox.controls(), masks=False,
                            anyOverlay=self.show_trays or self.show_labels or self.show_terrain)
        return ui_state, telemetry

    @Property(bool, notify=audienceOpenChanged)
    def audienceOpen(self):
        return self._audience_open

    @Property("QVariantMap", notify=audienceChanged)
    def audience(self):
        return self._audience

    @Property("QVariantList", notify=audienceBadgesChanged)
    def audienceBadges(self):
        # Keep the Repeater stable on source-only ticks.
        return self._audience.get("badges", [])

    @Slot()
    def toggleAudience(self):
        self.setAudienceOpen(not self._audience_open)

    @Slot(bool)
    def setAudienceOpen(self, enabled):
        if enabled == self._audience_open or (enabled and self.closed):
            return
        self._audience_open = enabled
        pending = [self.audienceOpenChanged]
        if enabled:
            self._stage_audience(self._snapshot, self.flow.state["kind"], pending)
        else:
            self._reset_audience()
            self._audience = {}
            self._audience_viewport = None
            pending.extend((self.audienceChanged, self.audienceBadgesChanged))
        for signal in pending:
            signal.emit()

    @Slot(float, float)
    def setAudienceViewportSize(self, width, height):
        if (not self._audience_open or not (0 < width < float("inf") and 0 < height < float("inf"))
                or self._audience_viewport == (width, height)):
            return
        self._audience_viewport = width, height
        pending = []
        self._stage_audience(self._snapshot, self.flow.state["kind"], pending)
        for signal in pending:
            signal.emit()

    def _reset_audience(self):
        self._audience_scope = None
        self._audience_video = self._audience_shared_interactive = None
        self.renderer.reset_audience()
        if self.sandbox:
            self.sandbox.renderer.reset_audience()
        for kind in tuple(self._audience_active):
            self._audience_layer(kind, None)

    def _audience_layer(self, kind, frame=None, *, share=False):
        if share:
            self.images.share_with_audience(kind)
        else:
            self.images.publish(frame, kind=f"audience_{kind}")
        if share or frame is not None:
            self._audience_active.add(kind)
        else:
            self._audience_active.discard(kind)
        self._audience_revisions[kind + "Revision"] += 1

    def _audience_replay_text(self):
        flow = self.flow.state
        info = flow.get("replayInfo") or {}
        if info.get("error"):
            return "REPLAY · Unavailable"
        if not flow.get("steps"):
            return "REPLAY · " + (info.get("stepText") or "No steps")
        parts = ["REPLAY", f"Step {flow['step']}", info.get("stepLabel"),
                 info.get("stepUnit"), info.get("stepSummary")]
        return " · ".join(part for part in parts if part)

    def _audience_live(self, state, maintenance, own_distance):
        live = self.live
        queries = self.match.geometry if not maintenance and live.tool != "select" else None
        result = queries.result if queries and queries.result_current(state) else None
        updated, frame = self.renderer.audience_overlay(
            state, trays=self.show_trays, labels=self.show_labels, terrain=self.show_terrain,
            focus=frozenset() if maintenance else focus_units(live.unit_id, live.target_id, result),
            clear_ids=clear_targets(result),
        )
        if updated:
            self._audience_layer("overlay", frame)
        if own_distance:
            updated, frame = self.renderer.render_interactive(
                state, selected=live.object_id(state, live.unit_id), target=live.object_id(state, live.target_id),
                queries=queries, trays=self.show_trays, viewport=self._audience_viewport, audience=True,
            )
            if updated:
                self._audience_layer("interactive", frame)
        elif not maintenance and self._audience_shared_interactive != self._interactive_revision:
            self._audience_layer("interactive", share=self._has_interactive)
            self._audience_shared_interactive = self._interactive_revision
        return self.renderer.audience_badges

    def _audience_sandbox(self, scene):
        selection = self.sandbox
        renderer = selection.renderer
        updated, frame = renderer.overlay(
            scene, self.show_trays, self.show_labels, self.show_terrain, selection.dragging,
            focus=focus_units(selection.unit_id, selection.target_id, scene.result), audience=True,
        )
        if updated:
            self._audience_layer("overlay", frame)
        updated, frame = renderer.interactive(scene, selection, audience=True, viewport=self._audience_viewport)
        if updated:
            self._audience_layer("interactive", frame)
        return renderer.audience.badges

    def _stage_audience(self, state, flow_kind, pending):
        """Project the already staged operator snapshot without advancing any clock."""
        if not self._audience_open:
            return
        setup = not self.offline and state.stage not in ("playback", "recalibrate")
        recalibrating = state.stage == "recalibrate" or flow_kind == "recalibrate"
        mode = ("registration" if setup else "replay" if flow_kind == "replay"
                else "what_if" if self.sandbox else "live")
        maintenance = mode == "live" and (recalibrating or flow_kind in ("recovery", "debug")
                                          or self.flow.state.get("profileOpen", False))
        own_distance = (mode == "live" and not maintenance and self.live.tool == "distance"
                        and self._audience_viewport != self.live.viewport_size)
        scope = mode, maintenance, recalibrating, own_distance
        if scope != self._audience_scope:
            self._reset_audience()
            self._audience_scope = scope

        frame = state.source_image if setup else state.current.frame if recalibrating else None
        size = frame.shape[1::-1] if frame is not None else self._display_size
        if self._audience_video != self._image_revision:
            self._audience_layer("video", frame, share=frame is None)
            self._audience_video = self._image_revision

        badges, text = [], ""
        if mode == "replay":
            text = self._audience_replay_text()
            badges = self.flow.replay_view.badges
        elif mode == "what_if":
            text = "WHAT-IF · Tactical preview"
            badges = self._audience_sandbox(state.what_if)
        elif mode == "live":
            badges = self._audience_live(state, maintenance, own_distance)

        selected = target = ""
        hud, distance = {}, {}
        if mode in ("live", "what_if") and not maintenance:
            data = self._console
            selected, target = data["unitId"], data["targetId"]
            if data["tool"] == "distance" and data["query"]["showDistance"]:
                distance = data["query"]
            elif data["selected"] and data["tool"] in ("select", "distance") and not data.get("dragging", False):
                hud = {key: data[key] for key in (
                    "unitId", "side", "pointsText", "name", "classification", "statusTags", "stats",
                    "rulesSummary", "cardX", "cardY", "anchorX", "anchorY", "centerX", "centerY", "hasPosition",
                )}
        view = dict(mode=mode, badgeText=text, showBadge=bool(text), boardWidth=size[0], boardHeight=size[1],
                    viewport=self._audience_viewport, selected=selected, target=target, hud=hud, distance=distance,
                    badges=badges if self.show_labels else [], hasOverlay="overlay" in self._audience_active,
                    hasInteractive="interactive" in self._audience_active, **self._audience_revisions)
        if view != self._audience:
            if view["badges"] != self.audienceBadges:
                pending.append(self.audienceBadgesChanged)
            self._audience = view
            pending.append(self.audienceChanged)

    def _stage_sandbox(self, state, pending):
        selection = self.sandbox
        renderer = selection.renderer
        key = "what_if", renderer.video_key
        if key != self._video_key:
            self._video_key = key
            self.images.publish(renderer.background)
            self._display_size = renderer.size
            self._image_revision += 1
        updated, layer = renderer.overlay(state.what_if, self.show_trays, self.show_labels,
                                          self.show_terrain, selection.dragging,
                                          selection.unit_id if selection.tool == "select" else None,
                                          focus=focus_units(selection.unit_id, selection.target_id, state.what_if.result))
        if updated:
            if not selection.dragging:
                selection.reposition(badges_ready=True)
            self.images.publish(layer, kind="overlay")
            self._has_overlay = True
            self._overlay_revision += 1
            if self._badges != renderer.badges:
                self._badges = renderer.badges
                pending.append(self.badgesChanged)
        updated, layer = renderer.interactive(state.what_if, selection)
        if updated:
            self.images.publish(layer, kind="interactive")
            self._has_interactive = True
            self._interactive_revision += 1
        self._shown = state

    def _stage_display(self, state, flow_kind, pending):
        if self.sandbox:
            self._stage_sandbox(state, pending)
            return
        live = state.stage in ("playback", "recalibrate")
        selected = self.live.object_id(state, self.live.unit_id) if live else self.selected
        target = self.live.object_id(state, self.live.target_id) if live else None
        queries = self.match.geometry if live and flow_kind == "live" and self.live.tool != "select" else None
        if self.offline and queries is not None:
            # Seeks also publish directly, without an intervening match tick.
            queries.tick()

        in_replay = flow_kind == "replay"
        returning_from_replay = not in_replay and self._video_key is not None and self._video_key[0] in ("replay", "what_if")
        if in_replay:
            video_frame = self.flow.replay_view.render(
                state, self.match.replay, state.current.frame,
                show_trays=self.show_trays, show_labels=self.show_labels,
            )
            video_key = (flow_kind, self.flow.replay_view.image_key)
        else:
            video_key = (flow_kind, state.source_ref)
        if video_key != self._video_key:
            if not in_replay:
                video_frame = state.source_image if flow_kind == "recalibrate" else state.current.frame
            self.images.publish(video_frame, kind="video")
            self._display_size = video_frame.shape[1::-1]
            if not (in_replay or self.offline):
                self.match.present(state.source_ref)
            self._video_key = video_key
            self._image_revision += 1
        if in_replay:
            self.renderer.suspend_overlay()
        else:
            self._publish_live_overlays(
                state, selected=selected, target=target, queries=queries, synchronous=self.offline or returning_from_replay,
            )
        # Workflow actions use the latest state even while the unit layer lags.
        self._shown = state

        active_badges = (
            [] if not self.show_labels
            else self.flow.replay_view.badges if flow_kind == "replay"
            else self.renderer.badges if (self._has_overlay and (not live or flow_kind in ("live", "recovery", "debug")))
            else []
        )
        if active_badges != self._badges:
            self._badges = active_badges
            self.live.set_badges(active_badges)
            pending.append(self.badgesChanged)

    def _publish_live_overlays(self, state, *, selected, target, queries, synchronous):
        result = queries.result if queries and queries.result_current(state) else None
        focus = (focus_units(self.live.unit_id, self.live.target_id, result)
                 if state.stage == "playback" and state.mode == "live" else frozenset())
        overlay_updated, overlay_rgba = self.renderer.sync_overlay(
            state,
            selected=selected,
            masks=self.show_masks,
            trays=self.show_trays,
            labels=self.show_labels,
            terrain=self.show_terrain,
            selected_terrain=self.flow.selected_terrain_id,
            synchronous=synchronous, focus=focus, clear_ids=clear_targets(result),
        )
        # Resolve the latest display intent before accepting an asynchronous layer.
        if not overlay_updated:
            overlay_updated, overlay_rgba = self.renderer.poll_overlay(
                state.source_ref.generation, state.current.overlay_epoch)
        if overlay_updated:
            self.images.publish(overlay_rgba, kind="overlay")
            self._has_overlay = overlay_rgba is not None
            self._overlay_revision += 1

        int_updated, int_rgba = self.renderer.render_interactive(
            state,
            selected=selected,
            target=target,
            queries=queries, viewport=self.live.viewport_size,
            temporary_facing=not self.offline and queries is not None and self.live.tool in ("los", "move"),
            trays=self.show_trays,
            corners=self.corners if state.stage == "table" else None,
            points=self.corner_points if state.stage == "table" else (),
            flow=self.flow,
        )
        if int_updated:
            self.images.publish(int_rgba, kind="interactive")
            self._has_interactive = int_rgba is not None
            self._interactive_revision += 1

    @property
    def closed(self):
        return self.clock.closed

    @property
    def displayed_state(self):
        return self._shown

    @property
    def display_size(self):
        return self._display_size

    def clear_registration_vertices(self):
        self._manual_vertices.clear()

    def display_note(self, snapshot):
        if self._feedback is not None:
            initial_note, message = self._feedback
            if snapshot.note == initial_note:
                return message
            self._feedback = None
        return snapshot.note

    def publish_local_change(self, *, notice=None):
        if notice is not None:
            self.notice = notice
        self._local_revision += 1
        self._publish()

    def refresh_view(self, receipt=None, *, feedback=None):
        self.notice = receipt.reason if receipt is not None and receipt.status == "rejected" else ""
        if feedback is not None:
            self._feedback = (self.match.snapshot().note, feedback)
        self.publish_local_change()
        return receipt is None or receipt.status != "rejected"

    @Slot(float, float, bool, int, int)
    def click(self, x, y, positive, image_revision, badge_index=-1):
        if self.closed or self.match.snapshot().registration_finishing:
            return
        if image_revision != self._image_revision or self._shown is None:
            self.publish_local_change(notice="The displayed frame changed. Please click again.")
            return
        shown = self._shown
        width, height = self._display_size
        if not (0 <= x < width and 0 <= y < height):
            return
        if self.sandbox:
            if positive:
                self.sandbox.press(np.array([x, y]))
                self.refresh_view(self.sandbox.release(np.array([x, y]), False))
            else:
                self.escapeLive()
            return
        if self.flow.click(x, y, positive, shown):
            return
        if shown.stage == "table":
            if self.table_mode == "manual":
                if not positive:
                    self.undo()
                    return
                if len(self.corner_points) < 4:
                    self.corner_points.append([x, y])
                self.corners = None
                if len(self.corner_points) == 4:
                    try:
                        self.corners = order_corners(self.corner_points)
                    except ValueError as error:
                        self.publish_local_change(notice=str(error))
                        return
                self.refresh_view()
            return
        if shown.stage == "playback":
            visible = self._view["hasOverlay"] and self._view["anyOverlay"]
            self.live.click(shown, x, y, positive, hit_units=self.renderer.hit_units if visible else None)
            self.refresh_view()
            return
        if shown.stage != "register" or shown.registration_locked:
            return
        if self.mode in ("Quad", "Rectangle"):
            if not positive:
                if self._manual_vertices:
                    self._manual_vertices.pop()
                    self.refresh_view()
                else:
                    last_manual = self.match.registration.last_manual_object
                    bindings = shown.units.bindings
                    unconfirmed = set(shown.registration_unconfirmed)
                    if last_manual == self.selected and (self.selected not in bindings or self.selected in unconfirmed):
                        self.undo()
                    else:
                        self.publish_local_change(notice="Use Undo (Ctrl+Z) to remove a previous mask.")
            elif self.mode == "Quad":
                vertices = [*self._manual_vertices, [x, y]]
                if len(vertices) == 4:
                    self._submit_manual_mask(vertices)
                else:
                    self._manual_vertices = vertices
                    self.refresh_view()
            return
        if self.mode == "Assign":
            if not positive:
                if self.flow.selected_terrain_id:
                    self.flow.clearTerrainSelection()
                return
            hit = self._unit_object_at(shown, x, y, badge_index)
            if hit is not None:
                self._clear_terrain_ui()
                self.selected = hit
                self._edit_existing = True
                self.refresh_view()
                return
            terrain_hit = self._terrain_at(shown, x, y, badge_index)
            if terrain_hit is not None:
                self.flow.selectTerrain(terrain_hit, False, x / max(1, width), y / max(1, height))
                return
            if self.flow.selected_terrain_id:
                self.flow.clearTerrainSelection()
                return
            self.publish_local_change(notice="No mask or terrain here. Click a mask, label, or terrain to select it.")
            return
        source = transform_points([x, y], shown.board.homography["inverse_matrix"])
        if self.mode == "Front":
            unit_id = shown.units.bindings.get(self.selected)
            if unit_id is None or shown.observation_ref is None:
                self.publish_local_change(notice="Bind a type and wait for a tray before marking its front.")
                return
            receipt = self.match.scene_editing.set_front(unit_id, source, shown.observation_ref)
            if receipt.status != "rejected":
                self.mode = "Assign"
                self._edit_existing = False
        else:
            receipt = self.match.registration.point(self.selected, source, shown.source_ref, positive=positive)
        self.refresh_view(receipt)

    def _submit_manual_mask(self, vertices):
        shown = self._shown
        source = transform_points(vertices, shown.board.homography["inverse_matrix"])
        receipt = self.match.registration.manual_mask(self.selected, source, shown.source_ref)
        if receipt.status == "accepted":
            self._manual_vertices.clear()
        self.refresh_view(receipt)

    @Slot(float, float, float, float, int)
    def drawMaskRectangle(self, x0, y0, x1, y1, image_revision):
        if (self.closed or self.mode != "Rectangle" or not self._view["editable"]
                or self.flow.mode == "terrain" or image_revision != self._image_revision):
            return
        self._submit_manual_mask(clamped_rectangle(x0, y0, x1, y1, self._display_size))

    def _badge_at(self, index, kind):
        if self.show_labels and 0 <= index < len(self._badges):
            badge = self._badges[index]
            if badge.get("kind") == kind:
                return badge
        return None

    def _unit_object_at(self, state, x, y, badge_index=-1):
        if state is None:
            return None
        prediction = state.current.prediction
        if prediction is None:
            return None
        height, width = state.current.frame.shape[:2]
        if not (0 <= x < width and 0 <= y < height):
            return None
        ix, iy = int(x), int(y)
        for obj, mask in reversed(list(zip(prediction["object_ids"], prediction["masks"]))):
            if iy < mask.shape[0] and ix < mask.shape[1] and mask[iy, ix]:
                return int(obj)
        trays = prediction.get("trays", {})
        for obj in reversed(list(prediction["object_ids"])):
            tray = trays.get(obj)
            if tray is not None and cv2.pointPolygonTest(
                    np.asarray(tray["corners_image"], np.float32), (float(x), float(y)), False) >= 0:
                return int(obj)
        badge = self._badge_at(badge_index, "unit")
        if badge is not None:
            obj = int(badge.get("objectId", -1))
            if (obj > 0 and obj in prediction["object_ids"]
                    and badge.get("unitId", "") == state.units.bindings.get(obj, "")):
                return obj
        return None

    def _terrain_at(self, state, x, y, badge_index=-1):
        if state is None or state.board.homography is None or not state.rules.terrain or not self.show_terrain:
            return None
        height, width = state.current.frame.shape[:2]
        if not (0 <= x < width and 0 <= y < height):
            return None
        badge = self._badge_at(badge_index, "terrain")
        if badge and badge.get("unitId") and any(
                item.get("terrain_id") == badge["unitId"] for item in state.rules.terrain):
            return badge["unitId"]
        matrix = state.board.homography["matrix"]
        for item in reversed(state.rules.terrain):
            polygon = (transform_points(item["polygon_source"], matrix)
                       if item.get("polygon_source") is not None else np.asarray(item["polygon_image"], dtype=float))
            if len(polygon) >= 3 and cv2.pointPolygonTest(np.asarray(polygon, np.float32), (float(x), float(y)), False) >= 0:
                return str(item.get("terrain_id") or "")
        return None

    def _clear_terrain_ui(self):
        self.flow.clear_terrain_selection()

    @Slot(str)
    def setMode(self, mode):
        if mode in ("Points", "Assign", "Front", "Quad", "Rectangle") and self._view["editable"] and self.flow.mode != "terrain":
            if mode != self.mode:
                self._manual_vertices.clear()
            if mode != "Assign":
                self._clear_terrain_ui()
            self.mode = mode
            state = self.match.snapshot()
            ids = (state.current.prediction or {}).get("object_ids", ())
            if mode == "Assign" and self.selected not in ids and ids:
                # Drawing/points mode pre-selects a not-yet-created mask; fall back to the last assigned one.
                self.selected = self._last_bound if self._last_bound in ids else ids[-1]
                self._edit_existing = False
            elif mode in ("Points", "Quad", "Rectangle") and self.selected in state.units.bindings and not self._edit_existing:
                # After binding/front/fallback on a unit, returning to a drawing tool starts a new unit instead of overwriting it.
                self.selected = max(self.match.registration.known_ids(), default=0) + 1
            self.refresh_view()

    @Slot(int)
    def selectMask(self, object_id):
        if self._view["editable"] and self.flow.mode != "terrain":
            self._manual_vertices.clear()
            self._clear_terrain_ui()
            self.selected, self.mode = object_id, "Assign"
            self._edit_existing = True
            self.refresh_view()

    @Slot()
    def newObject(self):
        if self._view["editable"] and self.flow.mode != "terrain":
            self._manual_vertices.clear()
            self._clear_terrain_ui()
            self.selected = max(self.match.registration.known_ids(), default=0) + 1
            self._edit_existing = False
            if self.mode not in ("Quad", "Rectangle"):
                self.mode = "Points"
            self.refresh_view()

    @Slot(str)
    @Slot(str, str)
    def assign(self, type_id, source_entry_id="", *, object_id=None):
        if not self.closed and self.flow.mode != "terrain":
            self._clear_terrain_ui()
            object_id = self.selected if object_id is None else object_id
            receipt = self.match.registration.bind(object_id, type_id, source_entry_id=source_entry_id or None)
            self._hover_object_id = None
            if receipt.status != "rejected":
                self._manual_vertices.clear()
                self.selected = self._last_bound = object_id
                self._edit_existing = False
                if self.mode in ("Points", "Quad", "Rectangle"):
                    self.newObject()
                    return
                self.mode = "Assign"
            self.refresh_view(receipt)

    @Slot(float, float, int, int)
    def hoverType(self, x, y, image_revision, badge_index=-1):
        if image_revision != self._image_revision or not self._view["editable"] or self.flow.mode == "terrain":
            hit = None
        else:
            hit = self._unit_object_at(self._shown, x, y, badge_index)
        if hit != self._hover_object_id:
            self._hover_object_id = hit
            self.publish_local_change()

    @Slot()
    def clearHover(self):
        if self._hover_object_id is not None:
            self._hover_object_id = None
            self.publish_local_change()

    @Slot(str, float, float, int, str, int)
    def dropType(self, type_id, x, y, image_revision, source_entry_id="", badge_index=-1):
        self._hover_object_id = None
        if image_revision != self._image_revision or not self._view["editable"] or self.flow.mode == "terrain":
            return
        object_id = self._unit_object_at(self._shown, x, y, badge_index)
        if object_id is None:
            self.publish_local_change(notice="Drop the type onto a mask, tray, or unit label.")
            return
        self.assign(type_id, source_entry_id, object_id=object_id)

    @Slot()
    def unbind(self):
        if self.flow.mode == "terrain":
            return
        if self._last_bound == self.selected:
            self._last_bound = None
        self._edit_existing = True
        self._hover_object_id = None
        self.refresh_view(self.match.registration.unbind(self.selected))

    @Slot()
    def undo(self):
        if self.sandbox:
            self.sandboxEdit("undo", "")
            return
        if self.match.snapshot().registration_finishing:
            return
        if self._snapshot.stage == "table":
            if self.table_mode == "manual" and self.corner_points:
                self.corner_points.pop()
                self.corners = None
            self.refresh_view()
        elif self.flow.mode == "terrain":
            self.flow.undo_terrain_point(self.match.snapshot())
        else:
            if self._manual_vertices:
                self._manual_vertices.pop()
                self.refresh_view()
                return
            prompts = self.match.snapshot().registration_prompts
            receipt = self.match.registration.undo_point()
            if receipt.value is not None:
                self.selected = receipt.value
                self._edit_existing = False
            elif prompts and receipt.status != "rejected":
                self.selected = prompts[-1]["object_id"]
                self._edit_existing = False
            self.refresh_view(receipt)

    @Slot()
    def detectCorners(self):
        state = self.match.snapshot()
        if self.closed or state.stage != "table":
            return
        self.table_mode, self.corner_method = "detecting", "lsd"
        self.corners, self.corner_points = None, []
        self.refresh_view(self.match.calibration.detect_corners(state.source_ref))

    @Slot()
    def manualCorners(self):
        if self._snapshot.stage == "table":
            self.table_mode, self.corner_method = "manual", "manual"
            self.corners, self.corner_points = None, []
            self.refresh_view()

    @Slot()
    def reviewDimensions(self):
        if self.corners is not None:
            self.table_mode = "dimensions"
            self.refresh_view()

    @Slot()
    def backToCorners(self):
        self.table_mode = "manual" if self.corner_method == "manual" else "review"
        self.refresh_view()

    @Slot(str, str, result=bool)
    def confirmTable(self, width, depth):
        try:
            size = [float(width), float(depth)]
        except ValueError:
            self.publish_local_change(notice="Enter positive, finite table dimensions in both fields.")
            return False
        boundary = {"method": self.corner_method}
        receipt = self.match.calibration.confirm_table(self.corners, boundary, board_size_in=size)
        return self.refresh_view(receipt)

    @Slot(QUrl, str)
    def importList(self, url, side):
        if self.offline:
            return
        if url.isLocalFile():
            self.refresh_view(self.match.registration.import_unit_list(url.toLocalFile(), side))

    def _finish_or_start(self, *, start):
        if self.offline:
            return
        action = "starting" if start else "saving"
        if self._manual_vertices:
            self.refresh_view(CommandReceipt("rejected", f"Finish the four corners or undo the draft before {action}."))
            return
        if self.flow.mode == "terrain":
            if self.flow.points:
                self.refresh_view(CommandReceipt("rejected", f"Finish or cancel the terrain polygon before {action}."))
                return
            self.flow.leave_terrain()
        self._clear_terrain_ui()
        command = self.match.start if start else self.match.registration.finish_registration
        self.refresh_view(command())

    @Slot()
    def finish(self):
        self._finish_or_start(start=False)

    @Slot()
    def start(self):
        self._finish_or_start(start=True)

    @Slot()
    def reset(self):
        if self.offline:
            return
        self.flow.action("cancel")
        receipt = self.match.reset()
        if receipt.status != "rejected":
            self.selected, self.mode = 1, "Points"
            self._manual_vertices.clear()
            self._last_bound = None
            self._edit_existing = False
            self._hover_object_id = None
            self.live.clear()
        self.refresh_view(receipt)

    @Slot(QUrl)
    def loadArchive(self, path):
        if self.offline:
            return
        if not path.isLocalFile():
            self.refresh_view(CommandReceipt("rejected", "Choose a local registration file or folder."))
            return
        receipt = self.match.registration.load_archive(path.toLocalFile())
        if receipt.status != "rejected":
            self.flow.action("cancel")
            self.live.clear()
            state = self.match.snapshot()
            self.selected = next(iter(state.current.prediction["object_ids"]), 1)
            self._last_bound = None
            self._edit_existing = False
            self._hover_object_id = None
            self.mode = "Assign"
            self._manual_vertices.clear()
            self.corners, self.corner_points = None, []
        self.refresh_view(receipt)

    @Slot(str, float, float, bool)
    def sandboxPointer(self, phase, x, y, shift):
        selection = self.sandbox
        if not selection or self.closed:
            return
        point = np.array([x, y])
        if phase == "press":
            selection.press(point)
        elif phase == "release":
            self.refresh_view(selection.release(point, shift))
            return
        elif phase == "cancel":
            selection.cancel()
        elif phase != "move" or not selection.motion(point, shift):
            return
        self.publish_local_change()

    @Slot(str, str)
    def sandboxEdit(self, action, uid):
        if self.closed or not self.sandbox:
            return
        self.sandbox.cancel()
        api = self.match.what_if
        if action == "remove":
            self.refresh_view(api.remove_unit(uid))
        elif action == "undo":
            self.refresh_view(api.undo())
        elif action == "reset":
            if self.refresh_view(api.reset_sandbox()):
                self.telestration.reset()

    @Slot()
    def chooseSandboxFacing(self):
        if self.sandbox and not self.closed:
            self.refresh_view(self.sandbox.choose_facing())

    @Slot(str)
    def liveTool(self, tool):
        if not self.closed and (not self.offline or tool in ("select", "distance")):
            if self.sandbox:
                self.refresh_view(self.sandbox.set_tool(tool))
                return
            self.live.set_tool(tool, self.match.snapshot())
            self.refresh_view()

    @Slot(str)
    def holdFacingToken(self, token):
        if not self.closed and not self.offline and not self.sandbox:
            self.live.hold_facing_token(token)

    @Slot(str)
    def releaseFacingToken(self, token):
        if not self.sandbox:
            self.live.release_facing_token(token)

    @Slot(str)
    def selectFacing(self, token):
        if self.closed or self.offline:
            return
        state = self.match.snapshot()
        if self.sandbox:
            self.refresh_view(self.sandbox.set_facing(token))
            return
        if self.flow.kind(state) == "live":
            accepted = self.live.set_facing(token, state)
            self.refresh_view()
            if accepted and not state.playing:
                self.advance()

    @Slot(str)
    def inspectUnit(self, unit_id):
        if not self.closed:
            if self.sandbox:
                self.refresh_view(self.sandbox.inspect(unit_id))
                return
            self.live.inspect(unit_id, self.match.snapshot())
            self.refresh_view()

    @Slot(str, int)
    def removeUnit(self, unit_id, generation):
        self._set_unit_removed(unit_id, generation, removed=True)

    @Slot(str, int)
    def restoreUnit(self, unit_id, generation):
        self._set_unit_removed(unit_id, generation, removed=False)

    def _set_unit_removed(self, unit_id, generation, *, removed):
        if self.closed or self.offline:
            return
        state = self.match.snapshot()
        if (state.stage != "playback" or self.flow.kind(state) != "live"
                or state.source_ref.generation != generation or self.flow.state["profileOpen"]):
            return
        command = self.match.scene_editing.remove_unit if removed else self.match.scene_editing.restore_unit
        self.refresh_view(command(unit_id, state.source_ref))

    @Slot(float, float)
    def moveUnitCard(self, x, y):
        if not self.closed:
            (self.sandbox or self.live).set_card_anchor(x, y)
            self.refresh_view()

    @Slot(float, float)
    def setViewportSize(self, width, height):
        if self.sandbox and not self.closed:
            size = max(64, round(width)), max(64, round(height))
            if size != self._sandbox_size:
                self._sandbox_size = size
                self.publish_local_change()
        elif not self.closed and self.live.set_viewport_size(width, height) and self.live.unit_id is not None:
            self.publish_local_change()

    @Slot(str)
    def moveOrder(self, order):
        if not self.closed:
            if self.sandbox:
                self.refresh_view(self.sandbox.set_order(order))
                return
            self.live.set_order(order, self.match.snapshot())
            self.refresh_view()

    @Slot()
    def refreshQuery(self):
        if self.closed or self.offline or self.sandbox:
            return
        state = self.match.snapshot()
        if (state.stage == "playback" and self.flow.kind(state) == "live"
                and self.live.tool in ("move", "los", "distance")):
            self.live.refresh(state)
            self.refresh_view()

    @Slot()
    def clearSelection(self):
        if not self.closed:
            (self.sandbox or self.live).clear()
            self.refresh_view()

    @Slot()
    def doneTool(self):
        if not self.closed:
            (self.sandbox or self.live).done()
            self.refresh_view()

    @Slot()
    def escapeLive(self):
        if not self.closed:
            if not self.sandbox and self.flow.kind(self.match.snapshot()) != "live":
                self.flow.action("cancel")
                return
            (self.sandbox or self.live).escape()
            self.refresh_view()

    def _can_control_offline(self):
        return self.offline and not self.closed

    @Slot(float)
    def seekOffline(self, seconds):
        if self._can_control_offline():
            self.finishOfflineScrub(seconds, False)

    @Slot()
    def toggleOfflinePlayback(self):
        if self._can_control_offline():
            before = self.match.offline_position
            receipt = self.match.toggle_playback()
            if receipt.status == "accepted" and self.match.offline_position < before:
                self.telestration.reset()
            self.refresh_view(receipt)

    @Slot()
    def pauseOfflinePlayback(self):
        if self._can_control_offline():
            self.refresh_view(self.match.pause())

    @Slot(float, bool)
    def finishOfflineScrub(self, seconds, resume):
        if self._can_control_offline():
            receipt = self.match.seek(seconds)
            if receipt.status == "accepted":
                self.telestration.reset()
                if resume:
                    receipt = self.match.play(restart_at_end=False)
            self.refresh_view(receipt)

    @Slot(float)
    def setOfflineSpeed(self, speed):
        if self._can_control_offline():
            self.refresh_view(self.match.set_speed(speed))

    @Slot(float)
    def stepOffline(self, seconds):
        if self._can_control_offline():
            receipt = self.match.step(seconds)
            if receipt.status == "accepted":
                self.telestration.reset()
            self.refresh_view(receipt)

    @Slot(str, bool)
    def setOverlay(self, overlay, enabled):
        flag = bool(enabled)
        if overlay == "masks":
            self.show_masks = flag
        elif overlay == "trays":
            self.show_trays = flag
        elif overlay == "labels":
            self.show_labels = flag
        elif overlay == "terrain":
            self.show_terrain = flag
        else:
            return
        if self.sandbox:
            self._sandbox_overlays = None
        else:
            self._saved_overlays = self._saved_replay_overlays = None
        self.refresh_view()

    @Slot()
    def toggleAllOverlays(self):
        if self.closed:
            return
        overlays = ("show_trays", "show_labels")
        saved_attr = "_saved_replay_overlays"
        if self.sandbox:
            overlays = (*overlays, "show_terrain")
            saved_attr = "_sandbox_overlays"
        elif self.flow.kind(self._snapshot) != "replay":
            overlays = ("show_masks", *overlays, "show_terrain")
            saved_attr = "_saved_overlays"

        current = tuple(getattr(self, name) for name in overlays)
        saved = getattr(self, saved_attr)
        enabled = any(current)
        flags = (False,) * len(overlays) if enabled else saved or (True,) * len(overlays)
        setattr(self, saved_attr, current if enabled else None)
        for name, flag in zip(overlays, flags):
            setattr(self, name, flag)
        self.refresh_view()

    @Slot()
    def close(self):
        self.telestration.close()
        self.setAudienceOpen(False)
        self.clock.close()

    def _shutdown_display(self):
        self.clearMoveHover()
        self.renderer.close()
