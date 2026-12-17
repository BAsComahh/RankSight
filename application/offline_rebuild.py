"""Derive settled motion history from portable offline masks without running models."""
import argparse
from collections import Counter
from contextlib import closing, contextmanager
from functools import lru_cache
import json
from pathlib import Path
import shutil
import sqlite3
from uuid import uuid4
from zipfile import BadZipFile

import cv2
import numpy as np

from components.file_io import compact_json, rename_path
from components.registration.units import UnitRoster
from components.homography import transform_points
from components.image_io import load_image
from components.motion_history import MotionRecorder
from components.replay import _rebuild_records
from components.replay_frames import event_frame_key, replay_frame_score, save_replay_frame
from components.video_io import VideoSource

from .config import MOTION_PARAMETERS
from .offline import _publish, encode_sample_row, read_packed_sample, unpack_sample_masks, video_identity
from .offline_checkpoint import (_compare_history, _compare_sample, _continuation, _metadata, _result,
                                 _sample_index)


_PREFIX_ERROR = ("A verified --prefix-archive is required for exact historical IoU filtering "
                 "and replay screenshot scoring")


def _find_prefix(branch, prefix_archive):
    source, manifest, _ = branch
    boundary = manifest.get("resumed_from")
    offset = manifest.get("source_grid", {}).get("second_offset", 0)
    if not offset and not boundary:
        if prefix_archive is not None:
            raise ValueError("--prefix-archive requires a checkpoint branch")
        return None
    if not boundary or boundary["second"] != offset or boundary["frame"] != manifest["start_frame"]:
        raise ValueError(f"{_PREFIX_ERROR}: inconsistent branch boundary")
    if not offset and prefix_archive is None:
        return None
    if prefix_archive is not None:
        candidates = [Path(prefix_archive).resolve()]
    else:
        # Portable archives can be moved together. Prefer the recorded origin
        # and conventional sibling names before trying other sibling archives.
        candidates = []
        if origin := boundary.get("parent_archive"):
            candidates.append(Path(origin).resolve())
        candidates.append(source.parent / "prefix")
        candidates.extend(path.parent for path in source.parent.glob("*/offline.json"))
    errors = []
    for folder in dict.fromkeys(candidates):
        if folder == source:
            continue
        try:
            parent = _result(folder, allow_partial=True)
            left, original, _ = parent
            if original.get("resumed_from") or original.get("history_rebuild"):
                raise ValueError("Expected an original forward archive")
            ai, bi, _ = _continuation(parent, branch)
            frame = boundary["frame"]
            _, evidence = _compare_history(parent, branch, frame)
            _compare_sample(left, ai, source, bi, frame, evidence)
            # Tracker row order comes from the registration prediction. Binding
            # order separately controls MotionRecorder event numbering.
            prompts = parent[2].parent / "prompts.json"
            order = json.loads(prompts.read_text(encoding="utf-8-sig"))["object_ids"]
            branch_prompts = branch[2].parent / "prompts.json"
            if json.loads(branch_prompts.read_text(encoding="utf-8-sig"))["object_ids"] != order:
                raise ValueError(f"Registration object order differs in {branch_prompts}")
            bindings = UnitRoster.from_snapshot(original["roster"]).bindings
            if (any(type(obj) is not int for obj in order) or len(set(order)) != len(order)
                    or set(order) != bindings.keys()):
                raise ValueError(f"Invalid registration object order in {prompts}")
            cutoff = boundary["policy_cutoff"]
            if original.get("recovery_policy_events", [])[:cutoff] != manifest.get("recovery_policy_events", [])[:cutoff]:
                raise ValueError("Recovery policy prefix differs")
            rows = original["samples"][:offset]
            for row in rows:
                path = left / "samples" / f"{row['second']:06d}.npz"
                if not path.is_file():
                    raise ValueError(f"Missing parent mask at {path}")
            return left, rows, order, evidence
        except (OSError, EOFError, KeyError, TypeError, ValueError, sqlite3.Error, BadZipFile) as error:
            errors.append(f"{folder.name}: {error}")
    raise ValueError(f"{_PREFIX_ERROR}. " + ". ".join(errors[:3]))


def _sample_paths(root, manifest, prefix):
    if prefix is not None:
        parent, rows, _, _ = prefix
        for sample in rows:
            yield parent / "samples" / f"{sample['second']:06d}.npz", sample, False
    for sample in manifest["samples"]:
        yield root / "samples" / f"{sample['second']:06d}.npz", sample, True


def _load_sample(path):
    row, bits = read_packed_sample(path)
    return row, bits, unpack_sample_masks(bits, tuple(row["shape"]))


def _validate_prefix_masks(row, masks, unit_ids, order, evidence):
    ids, metadata = row["ids"], row["metadata"]
    present = set(ids)
    if ids != [obj for obj in order if obj in present] or metadata.get("object_ids", ids) != ids:
        raise ValueError("Mask rows disagree with registration order")
    expected = evidence[metadata["frame_index"]]
    if set(expected) != set(unit_ids.values()) or row["tracking"].keys() != expected.keys():
        raise ValueError("Mask rows disagree with recorded units")
    hidden = set(row["unavailable_ids"]) | set(row["inactive_ids"])
    visible = {obj for obj, mask in zip(ids, masks) if mask.any()}
    if (hidden != unit_ids.keys() - visible or not row["trays"].keys() <= {str(obj) for obj in visible}):
        raise ValueError("Published masks disagree with availability or tray IDs")
    plane_to_image = np.linalg.inv(metadata["image_to_plane"])
    for obj, uid in unit_ids.items():
        visibility, corners, status = expected[uid]
        tray = row["trays"].get(str(obj))
        if (visibility is not (obj in visible) or row["tracking"][uid]["visibility"] is not visibility
                or (status == "available") != (tray is not None)
                or (tray["corners_plane"] if tray is not None else None) != corners):
            raise ValueError(f"Mask for {uid} disagrees with committed visibility or geometry")
        if tray is not None:
            # Only the metric corners are stored in SQLite. Verify their raster
            # counterpart before it can influence IoU or replay frame selection.
            projected = transform_points(corners, plane_to_image)
            image = np.asarray(tray["corners_image"], dtype=float)
            if (image.shape != (4, 2) or projected.shape != image.shape
                    or not np.allclose(image, projected, rtol=0, atol=1e-6)):
                raise ValueError(f"Tray corners_image for {uid} disagree with committed plane geometry")


@contextmanager
def _sample_errors(path, writable):
    try:
        yield
    except (EOFError, OSError, KeyError, TypeError, ValueError, AttributeError, BadZipFile) as error:
        if writable:
            raise ValueError(f"Invalid offline sample {path} ({error})") from error
        raise ValueError(f"{_PREFIX_ERROR}: invalid {path} ({error})") from error


def _filter_samples(root, manifest, min_mask_iou, unit_ids, prefix):
    samples = {}
    rejected = Counter()
    rejected_positions = set()
    last_accepted = {}
    for path, sample, writable in _sample_paths(root, manifest, prefix):
        with _sample_errors(path, writable):
            row, bits, masks = _load_sample(path)
            metadata = row["metadata"]
            index = metadata["frame_index"]
            if (index != sample["frame"] or index in samples or not set(row["ids"]) <= unit_ids.keys()
                    or not set(row["tracking"]) <= set(unit_ids.values())
                    or list(masks.shape[:0:-1]) != metadata["image_size"]
                    or metadata.get("fps", manifest["fps"]) != manifest["fps"]
                    or (not writable and any(metadata.get(key) != manifest["board"][key]
                                              for key in ("homography", "image_to_plane", "calibration_version")))):
                raise ValueError(f"Inconsistent offline frame or bindings in {path.name}")
            if not writable:
                _validate_prefix_masks(row, masks, unit_ids, prefix[2], prefix[3])
            version = metadata["calibration_version"]
            changed = False
            scores = {}
            for obj, mask in zip(row["ids"], masks):
                tray = row["trays"].get(str(obj))
                if tray is None:
                    continue
                score = replay_frame_score(mask, tray["corners_image"], mask.shape)
                if not writable and score is None:
                    raise ValueError(f"Mask misses the recorded tray for {unit_ids[obj]}")
                scores[unit_ids[obj]] = (tray["corners_plane"], score)
                if (score[0] if score else 0.0) < min_mask_iou:
                    unit_id = unit_ids[obj]
                    rejected[unit_id] += 1
                    rejected_positions.add((unit_id, version, index))
                    del row["trays"][str(obj)]
                    row["fronts"].pop(str(obj), None)
                    changed = True
            for unit_id, tracking in row["tracking"].items():
                position = tracking.get("last_accepted_position")
                if position is None:
                    continue
                key = (unit_id, position["calibration_version"], position["frame_index"])
                if key in rejected_positions:
                    tracking["last_accepted_position"] = last_accepted.get(unit_id)
                    changed = True
                else:
                    last_accepted[unit_id] = position
            if writable and changed:
                np.savez_compressed(path, bits=bits, row=encode_sample_row(row))
            samples[index] = (path, version, scores)
    return samples, dict(sorted(rejected.items()))


def _registration_mask(folder, obj, uid, entry, board):
    """Older sample zero can contain the tracker output instead of the registration seed."""
    root = folder / f"object_{obj:03d}"
    selection, mask_path = root / "selection.json", root / "mask.png"
    if not selection.is_file() and not mask_path.is_file():
        return None
    if not selection.is_file() or not mask_path.is_file():
        raise ValueError(f"Incomplete registration reference for {uid}")
    item = json.loads(selection.read_text(encoding="utf-8-sig"))
    source = item.get("source") or {}
    if (item.get("object_id") != obj or item.get("unit_id") != uid or item.get("mask") != mask_path.name
            or source.get("frame_index") != entry["observation_frame_index"]
            or source.get("calibration_version") != entry["calibration_version"]
            or source.get("homography", {}).get("matrix") != board["homography"]["matrix"]
            or source.get("image_size") != board["homography"]["output_size"]):
        raise ValueError(f"Registration mask identity or calibration disagrees for {uid}")
    mask = load_image(mask_path, mode="gray")
    if list(mask.shape[::-1]) != source["image_size"]:
        raise ValueError(f"Registration mask dimensions disagree for {uid}")
    return mask


def _rebuild_database(path, manifest, samples, min_mask_iou, unit_ids):
    objects = {uid: obj for obj, uid in unit_ids.items()}
    cutoff = manifest["history_cutoff"]
    frames, references, events = {}, {}, []
    headers, rejected_units = [], []
    closing_entry = None
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("PRAGMA journal_mode=DELETE")
        connection.execute("PRAGMA foreign_keys=ON")
        _, metadata = _metadata(connection, manifest)
        # _metadata has checked RunSpec against SQLite. Pre-RunSpec archives
        # can also carry a complete set of thresholds for the old reset policy.
        motion = metadata.get("motion_parameters", {})
        if motion.keys() == MOTION_PARAMETERS.keys() - {"settle_policy"}:
            motion = dict(motion, settle_policy=None)
        elif "settle_policy" not in motion:
            motion = MOTION_PARAMETERS
        recorder = MotionRecorder(**motion)
        calibrations = {version: json.loads(payload)["board"] for version, payload in connection.execute(
            "SELECT version, payload FROM calibrations")}
        plane_to_image = {version: np.linalg.inv(board["image_to_plane"]) for version, board in calibrations.items()}
        original_reasons = {sequence: json.loads(payload).get("interruption_reason")
                            for sequence, payload in connection.execute(
                                "SELECT updated_sequence, payload FROM motion_events")}

        @lru_cache(maxsize=1)
        def masks_at(sample_path):
            row, _, masks = _load_sample(sample_path)
            return dict(zip(row["ids"], masks))

        for entry in _rebuild_records(connection, {}, cutoff):
            sequence = entry["sequence"]
            # GameData observes in registration order. SQL iteration is lexical,
            # which changes event IDs for simultaneous completions.
            if entry["units"].keys() != objects.keys():
                raise ValueError(f"History units disagree with registration bindings at sequence {sequence}")
            entry["units"] = {uid: entry["units"][uid] for uid in objects}
            version = entry["calibration_version"]
            index = entry["observation_frame_index"]
            references[(version, sequence)] = index
            board = calibrations[version]
            if entry["kind"] == "interruption" and "interruption_reason" not in entry:
                entry["interruption_reason"] = original_reasons.get(sequence) or "recording_interrupted"
            scores = {}
            for unit_id, unit in entry["units"].items():
                if unit["position_status"] != "available":
                    continue
                sample = samples.get(index)
                if sample is None:
                    raise ValueError(f"No offline mask sample for geometry frame {index}")
                sample_path, sample_version, saved_scores = sample
                saved = saved_scores.get(unit_id)
                seed = (_registration_mask(path.parent, objects[unit_id], unit_id, entry, board)
                        if entry["kind"] == "registration" else None)
                if seed is not None:
                    corners = transform_points(unit["corners_mm"], plane_to_image[version])
                    score = replay_frame_score(seed, corners, seed.shape)
                elif sample_version == version and saved is not None and saved[0] == unit["corners_mm"]:
                    score = saved[1]
                else:
                    mask = masks_at(sample_path).get(objects[unit_id])
                    if mask is None:
                        raise ValueError(f"No offline mask for {unit_id} at frame {index}")
                    if sample_version == version:
                        corners = transform_points(unit["corners_mm"], plane_to_image[version])
                    else:
                        source = unit.get("corners_source")
                        if source is None:
                            source = transform_points(unit["corners_mm"], np.linalg.inv(board["source_to_plane"]))
                        corners = transform_points(source, calibrations[sample_version]["homography"]["matrix"])
                    score = replay_frame_score(mask, corners, mask.shape)
                if (score[0] if score else 0.0) < min_mask_iou:
                    unit.update(corners_mm=None, corners_source=None, center_source=None,
                                position_status="unavailable")
                    rejected_units.append((compact_json(unit), unit_id, sequence))
                else:
                    scores[unit_id] = score

            updates = recorder.observe(entry, source_to_plane=board["source_to_plane"], frame_score=scores.get)
            entry["motion_event_ids"] = [event["event_id"] for event in updates]
            headers.append((compact_json({key: value for key, value in entry.items() if key != "units"}), sequence))
            events.extend(updates)
            if entry["kind"] == "registration":
                frames[(version, sequence)] = index

        if recorder.has_active:
            # The offline runner closes the match before publishing its history cutoff.
            closing_entry = {key: value for key, value in entry.items()
                             if key not in ("recovery", "tracking_interruptions", "geometry_gap")}
            closing_entry.update(sequence=cutoff + 1, kind="interruption", interruption_reason="session_closed")
            updates = recorder.observe(closing_entry)
            closing_entry["motion_event_ids"] = [event["event_id"] for event in updates]
            events.extend(updates)

        for event in events:
            if event["status"] == "completed":
                key = event_frame_key(event) or (event["calibration_version"], event["end"]["sequence"])
                frames[key] = references[key]

        with connection:
            connection.execute("DELETE FROM motion_events")
            connection.execute("DELETE FROM unit_history WHERE sequence>?", (cutoff,))
            connection.execute("DELETE FROM observations WHERE sequence>?", (cutoff,))
            connection.execute("""INSERT INTO metadata VALUES ('motion_parameters', ?)
                ON CONFLICT(key) DO UPDATE SET payload=excluded.payload""", (compact_json(recorder.parameters),))
            connection.executemany("UPDATE observations SET payload=? WHERE sequence=?", headers)
            connection.executemany("UPDATE unit_history SET payload=? WHERE unit_id=? AND sequence=?", rejected_units)
            if closing_entry is not None:
                sequence, stamp = closing_entry["sequence"], closing_entry["timestamp_seconds"]
                units = closing_entry.pop("units")
                connection.execute("INSERT INTO observations VALUES (?, ?, ?, ?)",
                                   (sequence, stamp, closing_entry["calibration_version"], compact_json(closing_entry)))
                connection.executemany("INSERT INTO unit_history VALUES (?, ?, ?, ?)",
                                       [(uid, sequence, stamp, compact_json(unit)) for uid, unit in units.items()])
            connection.executemany("INSERT INTO motion_events VALUES (?, ?, ?, ?, ?, ?, ?)", [
                (event["event_id"], event["unit_id"], event["kind"], event["start"]["timestamp_seconds"],
                 event.get("settled_since_seconds", event["end"]["timestamp_seconds"]),
                 event["updated_sequence"], compact_json(event)) for event in events])
        if connection.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
            raise ValueError("Derived history failed SQLite quick_check")
        if connection.execute("PRAGMA foreign_key_check").fetchone():
            raise ValueError("Derived history has a foreign key violation")
        if connection.execute("""SELECT 1 FROM observations o, json_each(o.payload, '$.motion_event_ids') AS id
                WHERE NOT EXISTS (SELECT 1 FROM motion_events m WHERE m.event_id=id.value) LIMIT 1""").fetchone():
            raise ValueError("Derived history references a missing motion event")
    if closing_entry is not None:
        manifest["history_cutoff"] = closing_entry["sequence"]
    return calibrations, frames


def rebuild_offline_history(source_archive, video, output_dir, *, min_mask_iou=0.50, prefix_archive=None):
    """Filter archived trays and rebuild observations, events and screenshots in a new directory."""
    source, output = Path(source_archive).resolve(), Path(output_dir).resolve()
    if output.exists() or output.is_relative_to(source):
        raise ValueError("Choose a new output directory outside the source archive")
    if not 0 <= min_mask_iou <= 1:
        raise ValueError("min_mask_iou must be in [0,1]")
    branch = _result(source, allow_partial=True)
    _, manifest, database = branch
    history = database.relative_to(source)
    prefix = _find_prefix(branch, prefix_archive)
    if prefix is None:
        _sample_index(manifest)
    if prefix is not None and output.is_relative_to(prefix[0]):
        raise ValueError("Choose a new output directory outside the prefix archive")
    if manifest["video"] != video_identity(video):
        raise ValueError("Video does not match the offline archive")
    unit_ids = UnitRoster.from_snapshot(manifest["roster"]).bindings

    output.parent.mkdir(parents=True, exist_ok=True)
    # Standard mkdir inherits the workspace ACL on Windows. The ACL survives rename.
    stage = output.parent / f".offline-rebuild-{uuid4().hex}"
    stage.mkdir()
    try:
        # A checkpoint resumes the original history, never the filtered derivative.
        def skip_originals(directory, names):
            here = Path(directory)
            skip = {"checkpoints"} if here == source else set()
            if here == source / history.parent:
                skip.update(("replay_frames", history.name + "-shm"))
            return skip

        manifest.pop("checkpoints", None)
        shutil.copytree(source, stage, dirs_exist_ok=True, ignore=skip_originals)
        samples, rejected = _filter_samples(stage, manifest, min_mask_iou, unit_ids, prefix)
        calibrations, frames = _rebuild_database(stage / history, manifest, samples, min_mask_iou, unit_ids)
        (stage / history.parent / "replay_frames").mkdir()
        with closing(VideoSource(video)) as decoder:
            for key, index in sorted(frames.items(), key=lambda item: item[1]):
                if not 0 <= index < decoder.frame_count:
                    raise ValueError(f"Replay frame {index} is outside the source video")
                homography = calibrations[key[0]]["homography"]
                frame = cv2.warpPerspective(decoder.read_frame(index), np.asarray(homography["matrix"]),
                                            tuple(homography["output_size"]))
                save_replay_frame(stage / history, key, frame)
        manifest["history_rebuild"] = {"min_mask_iou": min_mask_iou, "rejected_sample_trays": rejected}
        _publish(stage, manifest)
        if output.exists():
            raise FileExistsError(output)
        rename_path(stage, output)
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source_archive", type=Path)
    parser.add_argument("video", type=Path)
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--min-mask-iou", type=float, default=0.50)
    parser.add_argument("--prefix-archive", type=Path, help="Original forward archive for pre-checkpoint masks")
    args = parser.parse_args()
    try:
        print(rebuild_offline_history(args.source_archive, args.video, args.output_dir, min_mask_iou=args.min_mask_iou,
                                      prefix_archive=args.prefix_archive))
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.error(str(error))
