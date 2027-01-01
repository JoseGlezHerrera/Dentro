"""Where things live and which versions are pinned."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent.parent

# Videos, scenes and binaries stay outside the repo so they can never be committed.
DATA = Path(os.environ.get("DENTRO_DATA") or Path.home() / ".local/share/dentro")
SCENES = DATA / "scenes"
JOBS = DATA / "jobs"
CACHE = DATA / "cache"
PAUSED = DATA / "paused"
STATUS = DATA / "status.json"
LOCK = DATA / "worker.lock"
CONFIG = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "dentro" / "worker.env"
MEASUREMENTS = DATA / "measurements"

VIDEO_IMAGE = "localhost/dentro-video:9.0.3"
SOLVER_IMAGE = os.environ.get("DENTRO_SOLVER_IMAGE") or "localhost/dentro-colmap:4.2.1"
GPU_IMAGE = os.environ.get("DENTRO_GPU_IMAGE") or "localhost/dentro-gpu:1"

# "brush" trains on the graphics card. "points" only paints COLMAP's points, for machines without one.
TRAINER = os.environ.get("DENTRO_TRAINER") or "brush"
# The device handed to the container, and the adapter splat-transform picks ("cpu" when there is none).
GPU_DEVICE = os.environ.get("DENTRO_GPU_DEVICE", "/dev/dri/renderD128")
SPLAT_GPU = os.environ.get("DENTRO_SPLAT_GPU", "")

VIEWER = REPO / "apps" / "viewer" / "dist"
RESULTS = REPO / "docs" / "measurements" / "phase-0.md"


def worker_account() -> tuple[str, str]:
    """Address of the API and key of the worker, from the environment or from a file only this user can read."""
    found = dict(os.environ)
    if CONFIG.exists():
        lines = [
            line.split("=", 1) for line in CONFIG.read_text().splitlines() if "=" in line and not line.startswith("#")
        ]
        found = {key.strip(): value.strip() for key, value in lines} | found
    return found.get("DENTRO_API", ""), found.get("DENTRO_WORKER_TOKEN", "")
