"""From footage to a published scene, one resumable step at a time."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path

from . import cameras, frames, publish, train
from .errors import StepError
from .sandbox import CORES, STOP
from .state import STEPS, Scene
from .train import Recipe

FRAME_SIDE = 1920

Tell = Callable[[str, float], None]


@dataclass(frozen=True)
class Source:
    """Where the footage comes from. `fetch` leaves the video at a path, and runs only while its frames are missing."""

    identity: dict
    fetch: Callable[[Path], None] | None = None
    photos: Path | None = None


@dataclass(frozen=True)
class Options:
    per_second: float = 3.0
    max_frames: int = 400
    mapper: str = "global"
    camera_height: float = 1.45  # metres above the floor, for the scale
    threads: int = max(1, CORES - 4)
    runs: int = 1
    recipe: Recipe = field(default_factory=Recipe)
    sizes: tuple[int, ...] = (80_000, 350_000, 1_000_000)
    formats: tuple[str, ...] = ("spz", "sog")
    floaters: bool = True
    accept_poor: bool = False
    until: str = STEPS[-1]


def duration(seconds: float) -> str:
    return f"{seconds:.0f} s" if seconds < 90 else f"{seconds / 60:.1f} min"


def extract(scene: Scene, source: Source, out: Path, facts: dict, options: Options) -> None:
    if source.photos:
        return frames.from_photos(source.photos, out, facts)
    video = scene.root / "video"
    try:
        source.fetch(video)
        frames.from_video(
            video, out, scene.log("frames"), facts,
            per_second=options.per_second, limit=options.max_frames, side=FRAME_SIDE,
        )  # fmt: skip
    finally:
        video.unlink(missing_ok=True)


def process(
    scene: Scene, source: Source, options: Options, *,
    name: str, title: str, credits: list[dict] | None = None, tell: Tell = lambda *_: None,
) -> None:  # fmt: skip
    """Run what is still missing. Raises StepError when the footage or the machine is not good enough."""
    plan = STEPS[: STEPS.index(options.until) + 1]

    def pending(step: str, params: dict) -> bool:
        STOP.check()
        if scene.is_done(step, params):
            print(f"{step}: done already ({duration(scene.steps[step]['seconds'])})", flush=True)
            return False
        print(f"{step}: working", flush=True)
        tell(step, 0.0)
        return True

    given: dict = {"source": source.identity, "per_second": options.per_second, "limit": options.max_frames}
    if pending("frames", given):
        with scene.working("frames", given) as (out, facts):
            extract(scene, source, out, facts, options)
    if "cameras" not in plan:
        return

    given = {"mapper": options.mapper, "camera_height": options.camera_height}
    if pending("cameras", given):
        with scene.working("cameras", given) as (out, facts):
            cameras.solve(
                scene.path("frames"), out, scene.log("cameras"), facts,
                threads=options.threads, video=not source.photos, **given,
            )  # fmt: skip
    found = scene.facts("cameras")
    if found["advice"]:
        print(f"  {found['advice']}", flush=True)
    if found["quality"] == "poor" and not options.accept_poor:
        raise StepError(
            f"This capture would give a broken scene. {found['advice']}", "lost",
            placed=found["registered"], total=found["images"], gaps=found["gaps"][:5],
        )  # fmt: skip
    if "train" not in plan:
        return

    recipe = options.recipe
    given = {
        "steps": recipe.steps,
        "max_splats": recipe.max_splats,
        "sh_degree": recipe.sh_degree,
        "runs": options.runs,
    }
    if pending("train", given):
        train.chosen().check()
        with scene.working("train", given) as (out, facts):
            train.train(
                scene.path("cameras") / "dataset", out, scene.log("train"), facts,
                recipe=recipe, runs=options.runs, progress=lambda share: tell("train", share),
            )  # fmt: skip
    if "publish" not in plan:
        return

    given = {"title": title, "sizes": [*options.sizes], "formats": [*options.formats], "floaters": options.floaters}
    if credits:
        given["credits"] = credits
    if pending("publish", given):
        best = scene.path("train") / scene.facts("train")["best"] / "scene.ply"
        with scene.working("publish", given) as (out, facts):
            dataset = scene.path("cameras") / "dataset"
            publish.publish(
                best, scene.path("cameras") / "cameras.json", out, scene.log("publish"), facts, name=name, **given,
                polish=partial(train.chosen().polish, dataset), shine=recipe.sh_degree,
                progress=lambda share: tell("publish", share),
            )  # fmt: skip


def copy_of(original: Path) -> Callable[[Path], None]:
    """The sandbox relabels what it mounts, so it gets a copy and the original is never touched."""

    def fetch(target: Path) -> None:
        # Instant and free on btrfs and xfs, where both files share the same blocks.
        done = subprocess.run(["cp", "--reflink=auto", "--", original, target], capture_output=True, text=True)
        if done.returncode:
            raise StepError(f"Could not read {original}. {done.stderr.strip()}")

    return fetch


def forget(folder: Path) -> None:
    """Leave nothing of a capture on this computer."""
    if folder.exists():
        shutil.rmtree(folder)
