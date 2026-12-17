"""Optional dependencies installed alongside the project."""
from pathlib import Path
import sys


def enable_tracking_dependencies():
    dependencies = Path(__file__).resolve().parents[2] / "outputs/tracking_dependencies"
    if dependencies.is_dir() and str(dependencies) not in sys.path:
        sys.path.insert(0, str(dependencies))
