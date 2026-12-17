"""Rectified source-frame files shared by history recording and replay."""
from pathlib import Path

from components.boundary_detection.tray.geometry import replay_frame_score as replay_frame_score
from components.image_io import save_image


def replay_frame_path(history_path, key):
    version, sequence = key
    return Path(history_path).parent / "replay_frames" / f"v{version}_s{sequence}.jpg"


def save_replay_frame(history_path, key, frame):
    save_image(replay_frame_path(history_path, key), frame)


def event_frame_key(event):
    if "replay_frame" not in event:
        return event["calibration_version"], event["end"]["sequence"]
    frame = event["replay_frame"]
    if isinstance(frame, dict):
        version, sequence = frame.get("calibration_version"), frame.get("sequence")
        if type(version) is int and type(sequence) is int and version >= 0 and sequence > 0:
            return version, sequence
    return None
