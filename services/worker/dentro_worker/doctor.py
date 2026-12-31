"""Check that everything the worker needs is in place. Trains nothing."""

from __future__ import annotations

import shutil
import subprocess

from .gpu import NEEDED_VRAM_MB, read_vram
from .settings import DATA, GPU_IMAGE, SOLVER_IMAGE, VIDEO_IMAGE, VIEWER


def answer(*command: object) -> str | None:
    try:
        done = subprocess.run([*map(str, command)], capture_output=True, text=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    lines = (done.stdout or done.stderr).strip().splitlines()
    return lines[0] if done.returncode == 0 and lines else None


def image(name: str) -> tuple[bool, str]:
    found = answer("podman", "image", "inspect", "--format", "{{.Id}}", name)
    return bool(found), f"{name} {(found or 'missing')[:12]}"


def checks() -> list[tuple[str, bool, str]]:
    DATA.mkdir(parents=True, exist_ok=True)
    free_gb = shutil.disk_usage(DATA).free / 1e9
    vram = read_vram()
    return [
        ("video tools", *image(VIDEO_IMAGE)),
        ("camera solver", *image(SOLVER_IMAGE)),
        ("training and conversion", *image(GPU_IMAGE)),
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
