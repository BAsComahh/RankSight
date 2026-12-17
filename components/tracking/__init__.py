"""EdgeTAM video tracking initialized from the same registered instance masks."""

from pathlib import Path
from .dependencies import enable_tracking_dependencies

__all__ = ["create_tracker", "enable_tracking_dependencies"]


def create_tracker(name="edgetam", *, model_id=None, device=None, cache_dir=None):
    if name != "edgetam":
        raise ValueError("tracker must be edgetam")
    enable_tracking_dependencies()
    from .edgetam import EdgeTamTracker

    cache = Path(cache_dir) if cache_dir is not None else Path(__file__).resolve().parents[2] / "outputs/model_cache"
    return EdgeTamTracker(model_id, device, cache)
