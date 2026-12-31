"""Command line of the worker. `dentro build VIDEO` is the whole pipeline without a queue."""

from __future__ import annotations

import argparse
import fcntl
import re
import sys
import unicodedata
from pathlib import Path

from . import doctor, report, runner, server
from .api import Api
from .errors import StepError
from .pipeline import Options, Source, copy_of, process
from .settings import CONFIG, MEASUREMENTS, PAUSED, RESULTS, SCENES, worker_account
from .state import STEPS, Scene
from .train import Recipe

DEFAULTS = Options()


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
    build.add_argument("--frames-per-second", type=float, default=DEFAULTS.per_second)
    build.add_argument("--max-frames", type=int, default=DEFAULTS.max_frames)
    build.add_argument("--mapper", choices=["global", "incremental", "both"], default=DEFAULTS.mapper)
    build.add_argument(
        "--camera-height", type=float, default=DEFAULTS.camera_height, help="metres above the floor, for the scale"
    )
    build.add_argument("--threads", type=int, default=DEFAULTS.threads)
    build.add_argument("--runs", type=int, default=DEFAULTS.runs, help="training runs; from two on, the best is kept")
    build.add_argument("--train-steps", type=int, default=DEFAULTS.recipe.steps)
    build.add_argument("--max-splats", type=int, default=DEFAULTS.recipe.max_splats)
    build.add_argument(
        "--sh-degree",
        type=int,
        choices=range(4),
        default=DEFAULTS.recipe.sh_degree,
        help="view-dependent colour detail",
    )
    build.add_argument("--sizes", type=int, nargs="+", default=[*DEFAULTS.sizes], help="splats per variant")
    build.add_argument("--keep-floaters", action="store_true")

    view = commands.add_parser("serve", help="open the scenes in a browser")
    view.add_argument("scene", nargs="?")
    view.add_argument("--port", type=int, default=8000)
    view.add_argument("--phone", action="store_true", help="open it on the phone plugged in by USB")

    speed = commands.add_parser("measure", help="measure every variant on the phone plugged in by USB")
    speed.add_argument("scene", nargs="?")
    speed.add_argument("--port", type=int, default=8000)
    speed.add_argument("--seconds", type=int, default=20)

    commands.add_parser("work", help="process the videos people send, one after another")
    commands.add_parser("pause", help="stop working now and leave the computer free")
    commands.add_parser("resume", help="work again")
    commands.add_parser("status", help="what the worker is doing")
    commands.add_parser("report", help="write the phase 0 results table")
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
    options = Options(
        per_second=args.frames_per_second, max_frames=args.max_frames, mapper=args.mapper,
        camera_height=args.camera_height, threads=args.threads, runs=args.runs,
        recipe=Recipe(args.train_steps, args.max_splats, args.sh_degree), sizes=tuple(args.sizes),
        floaters=not args.keep_floaters, accept_poor=args.accept_poor, until=args.until,
    )  # fmt: skip
    if source.is_file():
        footage = Source(fingerprint(source), fetch=copy_of(source))
    else:
        footage = Source(fingerprint(source), photos=source)
    credits = [{"text": text, "link": link} for text, link in args.credit]
    title = args.title or name.replace("-", " ").capitalize()
    process(scene, footage, options, name=name, title=title, credits=credits)
    if args.until == STEPS[-1]:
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
            case "work":
                address, token = worker_account()
                if not address or not token:
                    raise StepError(f"Set DENTRO_API and DENTRO_WORKER_TOKEN, or write them in {CONFIG}")
                try:
                    api = Api(address, token)
                except ValueError as error:
                    raise StepError(f"DENTRO_API: {error}") from error
                runner.Worker(api).run()
            case "pause":
                PAUSED.parent.mkdir(parents=True, exist_ok=True)
                PAUSED.touch()
                print("Paused. A job in progress goes back to the queue, and nothing finished is lost.")
            case "resume":
                PAUSED.unlink(missing_ok=True)
                print("Working again.")
            case "status":
                print(runner.describe())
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
