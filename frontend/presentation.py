"""Window-local selection; never owns tracking or Missing state."""

from components.registration.rule_state import retained_tray


def unit_removed(state, unit_id):
    unit = state.units.units.get(unit_id)
    if unit is None:
        return False
    defaults = state.units.types[unit["type_id"]].get("attributes", {})
    return unit["attributes"].get("removed", defaults.get("removed")) is True


def can_recover_unit(state, unit_id):
    tracking = state.tracking.get(unit_id)
    return (state.stage == "playback" and state.tracker_initialized
            and not state.model_failed and tracking is not None and tracking.active and tracking.status == "failed"
            and tracking.recovery_phase not in ("queued", "searching"))


def live_units_key(state):
    """Source playback alone changes none of the roster or observation inputs."""
    return (state.source_ref.generation, state.stage, state.mode, state.board.calibration_version,
            state.current.view_revision, state.current.overlay_epoch, state.tracker_initialized,
            state.model_failed, state.startup_ready, state.units.types, tuple(state.units.bindings.items()),
            state.units.units, state.recovery["busy"], state.recovery["preview_revision"],
            state.tracking, state.recovery["active"], state.recovery["candidate_generation"],
            state.recovery["review_unit_id"], state.recovery["labels"])


def live_units(state):
    rows = {"A": [], "B": []}
    removed = []
    if state.stage == "playback":
        prediction = state.current.prediction or {}
        for obj, unit_id in state.units.bindings.items():
            unit = state.units.units[unit_id]
            catalog = state.units.types[unit["type_id"]]
            side = catalog.get("list_id", "A")
            name = catalog.get("unit_name") or catalog.get("name") or catalog.get("classification") or unit["type_id"]
            classification = catalog.get("classification") or catalog.get("formation") or ""
            row = dict(unitId=unit_id, name=name, side=side, severity="normal", statusText="Tracking",
                       details=classification if classification != name else "", canRecover=False)
            if unit_removed(state, unit_id):
                removed.append({**row, "severity": "removed", "statusText": "Removed"})
                continue
            tracking = state.tracking.get(unit_id)
            issues = unit_uncertainties(state, obj)
            if tracking is not None and not tracking.active:
                row.update(statusText="Routed")
            elif tracking is not None and tracking.status == "failed":
                recoverable = can_recover_unit(state, unit_id)
                if tracking.manual_recovery_required:
                    label = "Restored · Mark to recover" if recoverable else "Restored · Missing position"
                elif tracking.recovery_phase in ("queued", "searching"):
                    label = "Missing · Automatic search"
                else:
                    label = "Missing · Recover" if recoverable else "Missing"
                details = " · ".join(filter(None, (row["details"], tracking.recovery_note or issues.get("mask", ""))))
                row.update(severity="danger", statusText=label, canRecover=recoverable,
                           details=details)
            else:
                attention = []
                if obj in prediction.get("unavailable_ids", ()):
                    attention.append("Mask missing")
                if obj not in prediction.get("trays", {}):
                    held = (retained_tray(prediction, state.tracking, obj, unit_id, state.board.calibration_version,
                                          image_to_plane=state.board.image_to_plane)
                            if state.mode == "live" and not attention else None)
                    attention.append("Occluded" if held is not None else "Tray missing")
                if attention:
                    row.update(severity="warning", statusText=" · ".join(attention))
            rows[side].append(row)
    return dict(rowsA=rows["A"], rowsB=rows["B"], removedRows=removed, removedCount=len(removed),
                totalCount=len(rows["A"]) + len(rows["B"]) + len(removed), generation=state.source_ref.generation)


def unit_uncertainties(state, object_id):
    """Attention flags, independent of the algorithm's retained provenance."""
    prediction = state.current.prediction or {}
    unit_id = state.units.bindings.get(object_id)
    tracking = state.tracking.get(unit_id)
    if (object_id in prediction.get("inactive_ids", ()) or
            tracking is not None and (not tracking.active or tracking.status == "pending")):
        return {}
    issues = {}
    if tracking is not None and tracking.status == "failed":
        phase = tracking.recovery_phase
        if tracking.recovery_update_error:
            issues["mask"] = f"Recovery failed: {tracking.recovery_update_error}"
            if phase == "review":
                issues["mask"] += " · Candidate ready for review"
        elif phase in ("queued", "searching"):
            return {}
        elif phase == "review":
            issues["mask"] = "Candidate ready for review"
        elif tracking.visibility is False:
            issues["mask"] = "Estimated"
        if ("mask" in issues and tracking.recovery_note and
                (not tracking.recovery_update_error or tracking.recovery_update_error not in tracking.recovery_note)):
            issues["mask"] += f" · {tracking.recovery_note}"
    return issues
