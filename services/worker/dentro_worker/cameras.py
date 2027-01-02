"""Work out where the phone was in every frame. COLMAP runs in a locked-down container."""

from __future__ import annotations

import json
from pathlib import Path

from . import sandbox
from .errors import StepError
from .sandbox import Limits
from .settings import SOLVER_IMAGE

GOOD, USABLE = 0.9, 0.7
# How much things move in the picture besides turning, in thousandths of its long side: under 2.5 for somebody who turns on
# the spot, and over 14 for everybody who has walked so far. See docs/measurements/phase-2.md.
LEAST_SHIFT = 5.0
MAX_IMAGE_SIDE = 1920
OVERLAP, KEY_EVERY = 12, 6
# A phone's 1x lens sees about 26 mm equivalent. Photos bring their own EXIF instead.
PHONE_FOCAL_FACTOR, UNKNOWN_FOCAL_FACTOR = 0.75, 1.2


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02d}"


def find_gaps(times: dict[str, float], missing: list[str], shortest: int = 2) -> list[tuple[float, float]]:
    """Stretches of video where at least `shortest` frames in a row could not be placed."""
    lost, gaps, streak = set(missing), [], []
    for name in [*sorted(times), None]:
        if name in lost:
            streak.append(times[name])
            continue
        if len(streak) >= shortest:
            gaps.append((streak[0], streak[-1]))
        streak = []
    return gaps


def verdict(placed: int, total: int, gaps: list[tuple[float, float]]) -> tuple[str, str]:
    """Quality label, and what to record again when it is not good."""
    share = placed / total if total else 0.0
    where = ", ".join(f"{clock(a)}-{clock(b)}" for a, b in gaps[:5])
    advice = "Record it again walking slower, with more light and without turning on the spot."
    if share >= GOOD:
        return "good", ""
    label = "usable" if share >= USABLE else "poor"
    detail = f" It got lost at {where}." if where else ""
    return label, f"Only {placed} of {total} frames could be placed ({share:.0%}).{detail} {advice}"


def solve(
    frames: Path, out: Path, log: Path, facts: dict, *, mapper: str, camera_height: float, threads: int, video: bool
) -> None:
    sandbox.require(SOLVER_IMAGE)
    focal = PHONE_FOCAL_FACTOR if video else UNKNOWN_FOCAL_FACTOR
    sandbox.run(
        SOLVER_IMAGE,
        ["--images=/images", "--out=/out", f"--mapper={mapper}", f"--overlap={OVERLAP}", f"--key-every={KEY_EVERY}",
         f"--max-image-size={MAX_IMAGE_SIDE}", f"--focal-factor={focal}", f"--camera-height={camera_height}",
         f"--threads={threads}", *(["--video"] if video else [])],
        log, what="Placing the cameras", limits=Limits(seconds=2400, memory="16g", cpus=threads),
        mounts=[(frames / "images", "/images", "ro"), (out, "/out", "rw")],
        on_line=lambda line: line.startswith("[solve]") and print("   ", line[8:], flush=True),
    )  # fmt: skip
    report = json.loads((out / "report.json").read_text())
    if report["shift"] is not None and report["shift"] < LEAST_SHIFT:
        raise StepError(
            "It was recorded without moving from the spot, and from there nothing tells how far things are. "
            "Record it again walking round the place.",
            "still",
        )
    if not report.get("chosen"):
        raise StepError(
            f"No camera could be placed. {verdict(0, report['images'], [])[1]}",
            "lost",
            placed=0,
            total=report["images"],
        )
    times_file = frames / "times.json"
    times = json.loads(times_file.read_text()) if times_file.exists() else {}
    gaps = find_gaps(times, report["missing"])
    quality, advice = verdict(report["registered"], report["images"], gaps)
    facts |= {k: v for k, v in report.items() if k != "missing"} | {"quality": quality, "advice": advice, "gaps": gaps}
