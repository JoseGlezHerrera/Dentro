"""Train the splats with Brush. The only step that needs the graphics card to itself."""

from __future__ import annotations

import os
import re
import threading
import time
from pathlib import Path

from .errors import StepError
from .settings import BRUSH
from .shell import run

NEEDED_VRAM_MB = 8000
MAX_RESOLUTION = 1920
HOLD_OUT_EVERY = 10
CHECKPOINTS = 5  # times the quality is measured along a run
REFINED = re.compile(r"Refine iter (\d+), (\d+) splats")
EVALUATED = re.compile(r"Eval iter (\d+): PSNR ([\d.]+), ssim ([\d.]+)")


def read_vram() -> tuple[int, int] | None:
    """Used and total MB of the largest AMD card, or None if there is none."""
    cards = []
    for total in Path("/sys/class/drm").glob("card*/device/mem_info_vram_total"):
        used = total.with_name("mem_info_vram_used")
        cards.append((int(total.read_text()) >> 20, int(used.read_text()) >> 20))
    if not cards:
        return None
    total_mb, used_mb = max(cards)
    return used_mb, total_mb


def require_free_gpu() -> None:
    vram = read_vram()
    if vram and vram[1] - vram[0] < NEEDED_VRAM_MB:
        raise StepError(
            f"Only {vram[1] - vram[0]} MB of video memory are free and training needs {NEEDED_VRAM_MB}. "
            "Close the game (or whatever is using the card) and run the same command again: it resumes here."
        )


class PeakVram:
    """Samples video memory while training. Counts everything on the card, not only Brush."""

    def __enter__(self) -> PeakVram:
        self.peak_mb = 0
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._sample, daemon=True)
        self._thread.start()
        return self

    def _sample(self) -> None:
        while not self._stop.wait(1.0):
            if vram := read_vram():
                self.peak_mb = max(self.peak_mb, vram[0])

    def __exit__(self, *_: object) -> None:
        self._stop.set()
        self._thread.join()


def command(dataset: Path, out: Path, *, steps: int, max_splats: int, sh_degree: int, seed: int, evaluate: bool) -> list:
    options = [
        BRUSH, dataset, "--total-train-iters", steps, "--max-splats", max_splats, "--sh-degree", sh_degree,
        "--max-resolution", MAX_RESOLUTION, "--growth-stop-iter", steps // 2, "--seed", seed,
        "--export-every", steps, "--export-path", out, "--export-name", "scene.ply",
    ]  # fmt: skip
    if evaluate:
        every = steps // CHECKPOINTS if steps % CHECKPOINTS == 0 else steps  # the last step must be one of them
        options += ["--eval-split-every", HOLD_OUT_EVERY, "--eval-every", every, "--eval-save-to-disk"]
    return options


def train_once(dataset: Path, out: Path, log: Path, *, seed: int, evaluate: bool, **options: int) -> dict:
    result: dict = {"seed": seed}
    last_shown = 0.0

    def watch(line: str) -> None:
        nonlocal last_shown
        if found := REFINED.search(line):
            result["splats"] = int(found[2])
            if time.monotonic() - last_shown > 15:
                last_shown = time.monotonic()
                print(f"    step {found[1]}: {int(found[2]):,} splats", flush=True)
        elif found := EVALUATED.search(line):
            result["psnr"], result["ssim"] = round(float(found[2]), 2), round(float(found[3]), 4)
            minutes = round((time.monotonic() - started) / 60, 1)
            result.setdefault("curve", []).append({"step": int(found[1]), "minutes": minutes, "psnr": result["psnr"]})
            print(f"    step {found[1]}: quality {result['psnr']} dB after {minutes} min", flush=True)

    started = time.monotonic()
    out.mkdir(parents=True)
    with PeakVram() as vram:
        run(
            command(dataset, out, seed=seed, evaluate=evaluate, **options),
            log, what="Training", on_line=watch, env=os.environ | {"RUST_LOG": "warn,brush_cli=info"},
        )  # fmt: skip
    if not (out / "scene.ply").is_file():
        raise StepError(f"Brush finished without writing the scene. Log: {log}")
    return result | {"seconds": round(time.monotonic() - started, 1), "peak_vram_mb": vram.peak_mb}


def train(dataset: Path, out: Path, log: Path, facts: dict, *, runs: int, **options: int) -> None:
    """Brush does not repeat itself exactly, so several runs can be compared and the best kept."""
    if not BRUSH.is_file():
        raise StepError("Brush is missing. Run phase0/setup.sh first.")
    require_free_gpu()
    results = []
    for seed in range(1, runs + 1):
        print(f"    run {seed} of {runs}", flush=True)
        folder = out / f"run-{seed}"
        run_log = log.with_name(f"{log.stem}-{seed}.log")
        results.append(train_once(dataset, folder, run_log, seed=seed, evaluate=runs > 1, **options))
    best = max(range(runs), key=lambda i: results[i].get("psnr", 0.0))
    facts |= {"runs": results, "best": f"run-{best + 1}"}
