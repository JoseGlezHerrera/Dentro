"""Where things live and which versions are pinned."""

from __future__ import annotations

import os
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPO = ROOT.parent

# Videos, scenes and binaries stay outside the repo so they can never be committed.
DATA = Path(os.environ.get("DENTRO_DATA") or Path.home() / ".local/share/dentro")
SCENES = DATA / "scenes"
MEASUREMENTS = DATA / "measurements"

SOLVER_IMAGE = "localhost/dentro-colmap:4.2.1"
BRUSH = Path(os.environ.get("DENTRO_BRUSH") or DATA / "bin" / "brush-cli")
SPLAT_TRANSFORM = ROOT / "tools" / "node_modules" / ".bin" / "splat-transform"
VIEWER = ROOT / "viewer" / "dist"
RESULTS = REPO / "docs" / "measurements" / "phase-0.md"
