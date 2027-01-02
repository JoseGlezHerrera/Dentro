"""Turn placed photos into splats. The only step that needs the graphics card to itself."""

from __future__ import annotations

import re
import shutil
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Protocol

from . import gpu, sandbox
from .errors import StepError
from .sandbox import Limits
from .settings import CACHE, GPU_DEVICE, GPU_IMAGE, SOLVER_IMAGE, TRAINER

MAX_RESOLUTION = 1920
HOLD_OUT_EVERY = 10
CHECKPOINTS = 5  # times the quality is measured along a run
POLISH_STEPS = 12_000
DATASET = ("images", "masks", "sparse")
REFINED = re.compile(r"Refine iter (\d+), (\d+) splats")
EVALUATED = re.compile(r"Eval iter (\d+): PSNR ([\d.]+), ssim ([\d.]+)")

Progress = Callable[[float], None]


@dataclass(frozen=True)
class Recipe:
    steps: int = 30_000
    max_splats: int = 1_500_000
    sh_degree: int = 1


class Trainer(Protocol):
    """All the pipeline knows about training. Leaves `scene.ply` in `out` and says how it went."""

    def check(self) -> None: ...

    def run(
        self, dataset: Path, out: Path, log: Path, recipe: Recipe, seed: int, evaluate: bool, progress: Progress
    ) -> dict: ...

    def polish(self, dataset: Path, scene: Path, out: Path, log: Path, splats: int, sh_degree: int) -> None:
        """Train a trimmed scene a little more, without letting it grow. Leaves `scene.ply` in `out`."""


class Brush:
    def check(self) -> None:
        sandbox.require(GPU_IMAGE)
        gpu.require_free()

    @staticmethod
    def command(recipe: Recipe, seed: int, evaluate: bool) -> list:
        steps = recipe.steps
        options = [
            "brush-cli", "/data", "--total-train-iters", steps, "--max-splats", recipe.max_splats,
            "--sh-degree", recipe.sh_degree, "--max-resolution", MAX_RESOLUTION, "--growth-stop-iter", steps // 2,
            "--seed", seed, "--export-every", steps, "--export-path", "/out", "--export-name", "scene.ply",
        ]  # fmt: skip
        if evaluate:
            every = steps // CHECKPOINTS if steps % CHECKPOINTS == 0 else steps  # the last step must be one of them
            options += ["--eval-split-every", HOLD_OUT_EVERY, "--eval-every", every, "--eval-save-to-disk"]
        return options

    def run(
        self, dataset: Path, out: Path, log: Path, recipe: Recipe, seed: int, evaluate: bool, progress: Progress
    ) -> dict:
        result: dict = {}
        started, last_shown = time.monotonic(), 0.0

        def watch(line: str) -> None:
            nonlocal last_shown
            if found := REFINED.search(line):
                result["splats"] = int(found[2])
                progress(int(found[1]) / recipe.steps)
                if time.monotonic() - last_shown > 15:
                    last_shown = time.monotonic()
                    print(f"    step {found[1]}: {int(found[2]):,} splats", flush=True)
            elif found := EVALUATED.search(line):
                result["psnr"], result["ssim"] = round(float(found[2]), 2), round(float(found[3]), 4)
                minutes = round((time.monotonic() - started) / 60, 1)
                result.setdefault("curve", []).append(
                    {"step": int(found[1]), "minutes": minutes, "psnr": result["psnr"]}
                )
                print(f"    step {found[1]}: quality {result['psnr']} dB after {minutes} min", flush=True)

        CACHE.mkdir(parents=True, exist_ok=True)
        with gpu.PeakVram() as vram:
            sandbox.run(
                GPU_IMAGE, self.command(recipe, seed, evaluate), log, what="Training", on_line=watch,
                limits=Limits(seconds=3600, memory="16g"), device=GPU_DEVICE,
                mounts=[(dataset, "/data", "ro"), (out, "/out", "rw"), (CACHE, "/cache", "rw")],
                env={"RUST_LOG": "warn,brush_cli=info"},
            )  # fmt: skip
        return result | {"peak_vram_mb": vram.peak_mb}

    @staticmethod
    def polish_command(splats: int, sh_degree: int) -> list[object]:
        return [
            "brush-cli", "/data", "--total-train-iters", POLISH_STEPS, "--max-splats", splats, "--growth-stop-iter", 0,
            "--sh-degree", sh_degree, "--max-resolution", MAX_RESOLUTION, "--seed", 1,
            "--export-every", POLISH_STEPS, "--export-path", "/out", "--export-name", "scene.ply",
        ]  # fmt: skip

    def polish(self, dataset: Path, scene: Path, out: Path, log: Path, splats: int, sh_degree: int) -> None:
        # Brush starts from a file with this name if it finds it among the photos.
        given = [(dataset / part, f"/data/{part}", "ro") for part in DATASET if (dataset / part).exists()]
        sandbox.run(
            GPU_IMAGE, self.polish_command(splats, sh_degree), log, what="Polishing",
            limits=Limits(seconds=1800, memory="16g"), device=GPU_DEVICE,
            mounts=[*given, (scene, "/data/init.ply", "ro"), (out, "/out", "rw"), (CACHE, "/cache", "rw")],
            env={"RUST_LOG": "warn,brush_cli=info"},
        )  # fmt: skip


class Points:
    """No training: paints the points COLMAP found. For tests and machines without a graphics card."""

    def check(self) -> None:
        sandbox.require(SOLVER_IMAGE)

    def run(
        self, dataset: Path, out: Path, log: Path, recipe: Recipe, seed: int, evaluate: bool, progress: Progress
    ) -> dict:
        sandbox.run(
            SOLVER_IMAGE, ["/data/sparse/0", "/out/scene.ply"], log, what="Painting the points",
            limits=Limits(seconds=300), entrypoint=["python", "/opt/solver/points_to_splats.py"],
            mounts=[(dataset, "/data", "ro"), (out, "/out", "rw")],
        )  # fmt: skip
        progress(1.0)
        return {"peak_vram_mb": 0} | ({"psnr": 20.0 + seed} if evaluate else {})

    def polish(self, dataset: Path, scene: Path, out: Path, log: Path, splats: int, sh_degree: int) -> None:
        shutil.copyfile(scene, out / "scene.ply")


TRAINERS: dict[str, type[Trainer]] = {"brush": Brush, "points": Points}


def chosen() -> Trainer:
    if TRAINER not in TRAINERS:
        raise StepError(f"DENTRO_TRAINER must be one of {', '.join(TRAINERS)}, not {TRAINER}.")
    return TRAINERS[TRAINER]()


def train(dataset: Path, out: Path, log: Path, facts: dict, *, recipe: Recipe, runs: int, progress: Progress) -> None:
    """Brush does not repeat itself exactly, so several runs can be compared and the best kept."""
    trainer = chosen()
    trainer.check()
    results = []
    for seed in range(1, runs + 1):
        if runs > 1:
            print(f"    run {seed} of {runs}", flush=True)
        folder = out / f"run-{seed}"
        folder.mkdir()
        run_log = log.with_name(f"{log.stem}-{seed}.log")
        started = time.monotonic()

        def overall(share: float, done: int = seed - 1) -> None:
            progress((done + share) / runs)

        result = trainer.run(dataset, folder, run_log, recipe, seed, runs > 1, overall)
        if not (folder / "scene.ply").is_file():
            raise StepError(f"Training finished without writing the scene. Log: {run_log}")
        results.append({"seed": seed} | result | {"seconds": round(time.monotonic() - started, 1)})
    best = max(range(runs), key=lambda i: results[i].get("psnr", 0.0))
    facts |= {"runs": results, "best": f"run-{best + 1}", "recipe": asdict(recipe)}
