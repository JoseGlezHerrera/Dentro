"""Command line for phase 0. `dentro build VIDEO` is the whole pipeline."""

from __future__ import annotations

import argparse
import fcntl
import os
import re
import sys
import unicodedata
from pathlib import Path

from . import cameras, doctor, frames, publish, report, server, train
from .errors import StepError
from .settings import MEASUREMENTS, RESULTS, SCENES
from .state import STEPS, Scene


def slug(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", plain).strip("-")[:60]


def fingerprint(source: Path) -> dict:
    """Enough to notice that a scene name is being reused for another capture."""
    stat = source.stat()
    return {"path": str(source), "size": stat.st_size, "modified": int(stat.st_mtime)}


def parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="dentro", description="Turn a video of a place into a scene you can enter.")
    commands = parser.add_subparsers(dest="command", required=True)

    build = commands.add_parser("build", help="process a video (or a folder of photos)")
    build.add_argument("source", type=Path)
    build.add_argument("--name", help="short name; taken from the file by default")
    build.add_argument("--title", help="title shown to visitors")
    build.add_argument(
        "--credit", nargs=2, action="append", default=[], metavar=("TEXT", "LINK"),
        help="shown on the page, for footage by somebody else; repeat it for the author and the licence",
    )  # fmt: skip
    build.add_argument("--until", choices=STEPS, default=STEPS[-1], help="stop after this step")
    build.add_argument("--redo", choices=STEPS, help="repeat from this step on")
    build.add_argument("--accept-poor", action="store_true", help="go on even if the capture is bad")
    build.add_argument("--frames-per-second", type=float, default=3.0)
    build.add_argument("--max-frames", type=int, default=400)
    build.add_argument("--mapper", choices=["global", "incremental", "both"], default="global")
    build.add_argument("--camera-height", type=float, default=1.45, help="metres above the floor, for the scale")
    build.add_argument("--threads", type=int, default=max(1, (os.cpu_count() or 4) - 4))
    build.add_argument("--runs", type=int, default=1, help="training runs; from two on, the best is kept")
    build.add_argument("--train-steps", type=int, default=30_000)
    build.add_argument("--max-splats", type=int, default=1_500_000)
    build.add_argument("--sh-degree", type=int, choices=range(4), default=1, help="view-dependent colour detail")
    build.add_argument("--sizes", type=int, nargs="+", default=[250_000, 500_000, 1_000_000], help="splats per variant")
    build.add_argument("--keep-floaters", action="store_true")

    view = commands.add_parser("serve", help="open the scenes in a browser")
    view.add_argument("scene", nargs="?")
    view.add_argument("--port", type=int, default=8000)
    view.add_argument("--phone", action="store_true", help="open it on the phone plugged in by USB")

    speed = commands.add_parser("measure", help="measure every variant on the phone plugged in by USB")
    speed.add_argument("scene", nargs="?")
    speed.add_argument("--port", type=int, default=8000)
    speed.add_argument("--seconds", type=int, default=20)

    commands.add_parser("report", help="write the results table")
    commands.add_parser("doctor", help="check the installation")
    return parser.parse_args(argv)


def build_scene(args: argparse.Namespace) -> None:
    source = args.source.expanduser().resolve()
    if not source.exists():
        raise StepError(f"{source} does not exist.")
    if not all(link.startswith("https://") for _, link in args.credit):
        raise StepError("The link in --credit must start with https://")
    name = slug(args.name or source.stem)
    if not name:
        raise StepError("Give the scene a name with --name.")
    scene = Scene(SCENES / name)
    scene.root.mkdir(parents=True, exist_ok=True)

    with (scene.root / ".lock").open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise StepError(f"{name} is already being processed.") from error
        previous = scene.steps.get("frames", {}).get("params", {}).get("source", {}).get("path")
        if previous and previous != str(source):
            raise StepError(f"{name} already comes from {previous}. Use another --name.")
        if args.redo:
            scene.forget(args.redo)
        run_steps(scene, name, source, args)


def run_steps(scene: Scene, name: str, source: Path, args: argparse.Namespace) -> None:
    is_video = source.is_file()
    plan = STEPS[: STEPS.index(args.until) + 1]

    def pending(step: str, params: dict) -> bool:
        if scene.is_done(step, params):
            print(f"{step}: done already ({report.duration(scene.steps[step]['seconds'])})")
            return False
        print(f"{step}: working", flush=True)
        return True

    given = {"source": fingerprint(source), "per_second": args.frames_per_second, "limit": args.max_frames}
    if pending("frames", given):
        with scene.working("frames", given) as (out, facts):
            if is_video:
                frames.from_video(
                    source, out, scene.log("frames"), facts,
                    per_second=args.frames_per_second, limit=args.max_frames, side=1920,
                )  # fmt: skip
            else:
                frames.from_photos(source, out, facts)
    if "cameras" not in plan:
        return

    given = {"mapper": args.mapper, "camera_height": args.camera_height}
    if pending("cameras", given):
        with scene.working("cameras", given) as (out, facts):
            cameras.solve(
                scene.path("frames"), out, scene.log("cameras"), facts,
                mapper=args.mapper, camera_height=args.camera_height, threads=args.threads, video=is_video,
            )  # fmt: skip
    facts = scene.facts("cameras")
    if facts["advice"]:
        print(f"  {facts['advice']}")
    if facts["quality"] == "poor" and not args.accept_poor:
        raise StepError("Stopped: this capture would give a broken scene. --accept-poor continues anyway.")
    if "train" not in plan:
        return

    given = {"steps": args.train_steps, "max_splats": args.max_splats, "sh_degree": args.sh_degree}
    if pending("train", given | {"runs": args.runs}):
        train.require_free_gpu()
        with scene.working("train", given | {"runs": args.runs}) as (out, facts):
            train.train(scene.path("cameras") / "dataset", out, scene.log("train"), facts, runs=args.runs, **given)
    if "publish" not in plan:
        return

    title = args.title or name.replace("-", " ").capitalize()
    given = {"title": title, "sizes": args.sizes, "floaters": not args.keep_floaters}
    if args.credit:
        given["credits"] = [{"text": text, "link": link} for text, link in args.credit]
    if pending("publish", given):
        best = scene.path("train") / scene.facts("train")["best"] / "scene.ply"
        with scene.working("publish", given) as (out, facts):
            publish.publish(best, scene.path("cameras") / "cameras.json", out, scene.log("publish"), facts, name=name, **given)
    print(f"Ready. Open it with: dentro serve {name}")


def main(argv: list[str] | None = None) -> int:
    args = parse(argv)
    try:
        match args.command:
            case "build":
                build_scene(args)
            case "serve":
                server.serve(args.port, args.phone, args.scene)
            case "measure":
                done = server.measure(args.port, args.scene, args.seconds)
                print(f"{done} measurements saved. Now run: dentro report")
            case "report":
                RESULTS.parent.mkdir(parents=True, exist_ok=True)
                RESULTS.write_text(report.build(SCENES, MEASUREMENTS))
                print(RESULTS)
            case "doctor":
                return doctor.report()
    except StepError as error:
        print(f"\n{error}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nStopped. Run the same command to pick up where it left off.", file=sys.stderr)
        return 130
    return 0
