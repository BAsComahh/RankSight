"""Fetch pinned optional tracking assets without changing the active Python environment.

Run with the project's RankSight Python: python tools/setup_tracking.py --backend edgetam
"""

import argparse
from datetime import datetime, timezone
import hashlib
from importlib import import_module
import importlib.metadata as metadata
import json
from pathlib import Path
import re
import subprocess
import sys


ROOT = Path(__file__).resolve().parents[1]
DEPENDENCIES = ROOT / "outputs/tracking_dependencies"
EDGETAM_REPO = "yonigozlan/EdgeTAM-hf"
EDGETAM_REVISION = "c266ce53b3fc00f0f495b583f6a116c4e57f53bb"
EDGETAM_FILES = ["config.json", "model.safetensors", "preprocessor_config.json",
                 "processor_config.json", "video_preprocessor_config.json"]
PINS = ["timm==1.0.30"]
PROTECTED = ["torch", "torchvision", "transformers", "numpy", "huggingface-hub"]


def versions(names):
    result = {}
    for name in names:
        try:
            result[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            result[name] = None
    return result


def check_core_packages(installed):
    missing = [name for name in PROTECTED if not installed.get(name)]
    if missing:
        raise RuntimeError("Missing core package versions: " + ", ".join(missing))
    for name in PROTECTED:
        try:
            import_module(name.replace("-", "_"))
        except Exception as error:
            raise RuntimeError(f"Cannot import {name}: {error}") from error
    return {"packages": PROTECTED}


def checksum(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, algorithm).hexdigest()


def file_record(path):
    return {"path": str(path), "bytes": path.stat().st_size, "sha256": checksum(path)}


def install_dependencies():
    DEPENDENCIES.mkdir(parents=True, exist_ok=True)
    installed = {dist.metadata.get("Name", "").lower().replace("_", "-"): dist.version
                 for dist in metadata.distributions(path=[str(DEPENDENCIES)])}
    pending = []
    for pin in PINS:
        name, version = pin.split("==")
        if name in installed and installed[name] != version:
            raise ValueError(f"{DEPENDENCIES} has {name}=={installed[name]}, expected {pin}; inspect this isolated directory")
        if name not in installed:
            pending.append(pin)
    if pending:
        command = [sys.executable, "-m", "pip", "--isolated", "install", "--target", str(DEPENDENCIES),
                   "--no-deps", "--disable-pip-version-check", "--no-input", "--retries", "0",
                   "--timeout", "20", "--index-url", "https://pypi.org/simple", *pending]
        result = subprocess.run(command, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError("Optional dependency install failed: " + (result.stderr or result.stdout)[-3000:])
    installed = {dist.metadata.get("Name", "").lower().replace("_", "-"): dist.version
                 for dist in metadata.distributions(path=[str(DEPENDENCIES)])}
    if any(installed.get(pin.split("==")[0]) != pin.split("==")[1] for pin in PINS):
        raise RuntimeError("Optional dependency versions do not match the requested pins")
    return {"path": str(DEPENDENCIES), "packages": PINS, "pip_no_deps": True}


def edgetam_snapshot(cache):
    from huggingface_hub import snapshot_download

    # Hub's supported downloader retains .incomplete data and atomically publishes blobs.
    path = Path(snapshot_download(EDGETAM_REPO, revision=EDGETAM_REVISION, cache_dir=str(cache),
                                  allow_patterns=EDGETAM_FILES, token=False, max_workers=2))
    return {"repo_id": EDGETAM_REPO, "revision": EDGETAM_REVISION, "path": str(path),
            "files": [file_record(path / name) for name in EDGETAM_FILES]}


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--backend", choices=["edgetam"], default="edgetam")
    parser.add_argument("--cache-dir", type=Path, default=ROOT / "outputs/model_cache")
    args = parser.parse_args()
    cache = args.cache_dir.resolve()
    cache.mkdir(parents=True, exist_ok=True)
    report = {"created_utc": datetime.now(timezone.utc).isoformat(), "python": sys.executable,
              "backends": [args.backend], "cache_dir": str(cache), "versions_before": versions(PROTECTED),
              "source_pins": {"edgetam": {"repo": f"https://huggingface.co/{EDGETAM_REPO}", "revision": EDGETAM_REVISION}},
              "requested_dependencies": {"edgetam": PINS}, "steps": {}}

    def attempt(name, operation):
        print(f"Setting up {name}...", flush=True)
        try:
            report["steps"][name] = {"status": "ready", **operation()}
        except Exception as exc:
            # Public downloads need no authentication; strip query strings from any error URLs.
            message = re.sub(r"(https?://[^\s?'\"<>]+)\?[^\s'\"<>]+", r"\1?<redacted>", str(exc))
            report["steps"][name] = {"status": "failed", "error": f"{type(exc).__name__}: {message}"}
            print(f"{name}: {report['steps'][name]['error']}", file=sys.stderr, flush=True)

    attempt("optional_dependencies", install_dependencies)
    attempt("edgetam_snapshot", lambda: edgetam_snapshot(cache))
    report["versions_after"] = versions(PROTECTED)
    attempt("core_packages", lambda: check_core_packages(report["versions_after"]))
    report["environment_versions_unchanged"] = report["versions_before"] == report["versions_after"]
    report["ready"] = report["environment_versions_unchanged"] and all(
        row["status"] == "ready" for row in report["steps"].values())
    destination = cache / f"setup_{args.backend}.json"
    partial = destination.with_suffix(".json.part")
    partial.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    partial.replace(destination)
    print(f"Setup report: {destination}")
    if not report["ready"]:
        print("Setup incomplete. Check the report, restore public network access, and rerun this command.", file=sys.stderr)
    return 0 if report["ready"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
