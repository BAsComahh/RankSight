"""Version-specific state adapter for the streaming EdgeTAM session."""

from components.torch_runtime import bind_cuda_device
from .edgetam import EdgeTamTracker
from .edgetam_session import new_session
from .hf_session import TRANSFORMERS_VERSION as TRANSFORMERS_VERSION, _SESSION, validate_session


_TRACKER = ("object_ids", "registration_order", "_compact_roster", "_recoverable_ids",
            "index", "source_frame", "_image_shape", "_last_frame", "_registration_homography",
            "_registration_seeds", "_seed_pixel_areas")


def capture_tracker(tracker: EdgeTamTracker) -> dict:
    if type(tracker) is not EdgeTamTracker or tracker.session is None:
        raise ValueError("A checkpoint requires an initialized streaming EdgeTAM session")
    session = tracker.session
    validate_session(session, configured=True, edge=True)
    return {"tracker": {key: getattr(tracker, key) for key in _TRACKER},
            "session": {key: getattr(session, key) for key in _SESSION},
            "dtype": str(session.dtype).removeprefix("torch."),
            "vision_features": session.cache._vision_features}


def restore_tracker(tracker: EdgeTamTracker, state: dict) -> EdgeTamTracker:
    import torch

    bind_cuda_device(tracker.device)
    session_data = state["session"]
    if set(session_data) != set(_SESSION) or set(state["tracker"]) != set(_TRACKER):
        raise ValueError("Incompatible EdgeTAM checkpoint fields")
    if session_data["obj_ids"] != state["tracker"]["object_ids"]:
        raise ValueError("Checkpoint EdgeTAM object order is inconsistent")
    session = new_session(tracker.processor, tracker.device, dtype=getattr(torch, state["dtype"]),
                          cache_size=session_data["max_vision_features_cache_size"])
    for key in _SESSION:
        setattr(session, key, session_data[key])
    session.cache._vision_features = state["vision_features"]
    for key in _TRACKER:
        setattr(tracker, key, state["tracker"][key])
    tracker.session = session
    # Do not call sync_dormant_objects here. This preserves the exact captured roster.
    return tracker
