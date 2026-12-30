"""Check that everything phase 0 needs is in place. Trains nothing."""

from __future__ import annotations

import shutil
import subprocess

from .settings import BRUSH, DATA, SOLVER_IMAGE, SPLAT_TRANSFORM, VIEWER
from .train import NEEDED_VRAM_MB, read_vram


def answer(*command: object) -> str | None:
    try:
        done = subprocess.run([*map(str, command)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = (done.stdout or done.stderr).strip().splitlines()
    return lines[0] if done.returncode == 0 and lines else None


def checks() -> list[tuple[str, bool, str]]:
    DATA.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(DATA).free / 1e9
    vram = read_vram()
    image = answer("podman", "image", "inspect", "--format", "{{.Id}}", SOLVER_IMAGE)
    ffmpeg = answer("ffmpeg", "-version")
    return [
        ("ffmpeg", bool(ffmpeg), (ffmpeg or "missing").split(" Copyright")[0]),
        ("COLMAP image", bool(image), f"{SOLVER_IMAGE} {(image or 'missing')[:12]}"),
        ("Brush", BRUSH.is_file(), answer(BRUSH, "--version") or "missing"),
        ("splat-transform", SPLAT_TRANSFORM.exists(), answer(SPLAT_TRANSFORM, "--version") or "missing"),
        ("page", (VIEWER / "index.html").is_file(), str(VIEWER)),
        ("disk", free_gb > 20, f"{free_gb:.0f} GB free in {DATA}"),
        (
            "graphics card",
            bool(vram) and vram[1] - vram[0] >= NEEDED_VRAM_MB,
            f"{(vram[1] - vram[0]) / 1000:.1f} GB free of {vram[1] / 1000:.1f}" if vram else "no AMD card found",
        ),
        ("adb (only for the phone)", bool(shutil.which("adb")), shutil.which("adb") or "missing"),
    ]


def report() -> int:
    failed = 0
    for name, ok, detail in checks():
        failed += not ok
        print(f"  {'ok     ' if ok else 'MISSING'}  {name}: {detail}")
    return int(failed > 0)
