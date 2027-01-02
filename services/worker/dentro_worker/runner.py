"""The worker: asks for work, does it, and makes way for whoever is using the computer."""

from __future__ import annotations

import fcntl
import json
import signal
import threading
import time
import traceback
from collections.abc import Callable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path

from . import gpu, sandbox
from .api import Api, Refused, Unreachable, patiently
from .errors import StepError, Stopped
from .pipeline import Options, Source, duration, forget, process
from .sandbox import STOP
from .settings import JOBS, LOCK, PAUSED, SPLAT_GPU, STATUS, TRAINER
from .state import Scene, write_json

ASK_EVERY = 30.0  # seconds between questions while there is no work. Each one spends from a free plan
ASK_EVERY_HERE = 2.0  # the same, when the API is on this computer
LOOK_EVERY = 2.0  # seconds between looks at whether somebody needs the computer
NEEDED_MEMORY_GB = 8.0  # the most demanding step takes 5, and the rest is for whoever is using the computer
LEAST_MEMORY_GB = 1.5  # with less than this, the system is about to close somebody's programs
SCENE_KEYS = ("fovY", "aspect", "backdrop", "roamRadius", "frames", "variants")
# What only a new recording can fix. Anything else is our fault, and is tried again.
RECORDING = {
    "hdr", "lost", "not_a_video", "still", "too_few_frames", "too_large", "too_long", "too_short", "too_small",
}  # fmt: skip
# Finding floaters takes a graphics card. Without one, which only happens in checks, they stay.
OPTIONS = Options(sizes=(80_000, 350_000, 1_000_000), formats=("sog",), floaters=SPLAT_GPU != "cpu")


def say(message: str) -> None:
    print(message, flush=True)


def note(state: str, **facts: object) -> None:
    """For `dentro status`. Never says whose place it is."""
    write_json(STATUS, {"state": state, "since": time.time(), **facts})


def free_memory() -> float:
    """GB that programs can still ask for."""
    lines = Path("/proc/meminfo").read_text().splitlines()
    return int(next(line for line in lines if line.startswith("MemAvailable:")).split()[1]) / (1 << 20)


def needed_elsewhere() -> str | None:
    """Why the work has to stop, or None. A full card is no reason: while training, it is us who fill it."""
    if PAUSED.exists():
        return "paused"
    if TRAINER == "brush" and (name := gpu.game()):
        return f"{name} is using the graphics card"
    if free_memory() < LEAST_MEMORY_GB:
        return "the computer is running out of memory"
    return None


def no_room() -> str | None:
    """Why this is not the moment to start, or None."""
    if reason := needed_elsewhere():
        return reason
    vram = gpu.read_vram()
    if TRAINER == "brush" and vram and vram[1] - vram[0] < gpu.NEEDED_VRAM_MB:
        return "the graphics card is full"
    if free_memory() < NEEDED_MEMORY_GB:
        return "the computer is short of memory"
    return None


class Loan:
    """While a job is being done: renews it, and drops it if the computer or the place is taken away."""

    def __init__(self, api: Api, job: dict, busy: Callable[[], str | None] = needed_elsewhere) -> None:
        self.api, self.job, self.busy = api, job, busy
        self.step, self.share = "frames", 0.0
        self.every = job["lease_seconds"] / 6
        self._over = threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)

    def __enter__(self) -> Loan:
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self._over.set()
        self._thread.join()

    def tell(self, step: str, share: float) -> None:
        self.step, self.share = step, min(1.0, max(0.0, share))
        note("working", step=step, share=round(self.share, 3))

    def ask(self, action: str, **body: object) -> dict:
        path = f"/jobs/{self.job['id']}/{action}"
        return patiently(lambda: self.api.ask(path, lease=self.job["lease"], **body))

    def _watch(self) -> None:
        renewed = time.monotonic()
        while not self._over.wait(min(LOOK_EVERY, self.every)):
            try:
                if reason := self.busy():
                    return STOP.request(reason)
            except Exception:  # not knowing is no reason to lose the job
                traceback.print_exc()
            if time.monotonic() - renewed < self.every:
                continue
            try:
                self.api.ask(f"/jobs/{self.job['id']}/beat", lease=self.job["lease"], step=self.step, share=self.share)
                renewed = time.monotonic()
            except Refused:
                return STOP.request("gone")
            except Unreachable:
                pass  # the work goes on; if nobody else takes the job, the next beat keeps it


def deliver(loan: Loan, scene: Scene) -> None:
    published = scene.path("publish")
    made = json.loads((published / "scene.json").read_text())
    files = [{"file": variant["file"], "bytes": variant["bytes"]} for variant in made["variants"]]
    for name, url in loan.ask("outputs", files=files).items():
        STOP.check()
        loan.api.send(url, published / name)
    found = scene.facts("cameras")
    warning = None
    if found["quality"] != "good":
        warning = {"code": "lost", "placed": found["registered"], "total": found["images"], "gaps": found["gaps"][:5]}
    loan.ask("done", scene={key: made[key] for key in SCENE_KEYS}, warning=warning)


def do(api: Api, job: dict, busy: Callable[[], str | None] = needed_elsewhere) -> str:
    """One job, from the video to the scene. Says how it ended."""
    folder = JOBS / job["place"]
    scene = Scene(folder)
    video = job["video"]
    source = Source({"place": job["place"]}, fetch=lambda target: api.download(video["url"], target, video["bytes"]))
    with Loan(api, job, busy) as loan:
        try:
            process(scene, source, OPTIONS, name="scene", title="scene", tell=loan.tell)
            deliver(loan, scene)
        except Stopped as stopped:
            if stopped.args[0] == "gone":
                forget(folder)
                return "deleted by its owner"
            loan.ask("release")  # what is finished stays here, and the job goes on from there
            return f"handed back: {stopped}"
        except StepError as error:
            say(str(error))
            if error.code == "busy":
                loan.ask("release")
                return "handed back: the graphics card is taken"
            retry = error.code not in RECORDING
            facts = {
                key: value
                for key, value in error.facts.items()
                if key in {"placed", "total", "gaps", "seconds", "width", "height"}
            }
            loan.ask("failed", problem={"code": error.code, **facts}, retry=retry)
            if not retry:
                forget(folder)
            return f"failed: {error.code}"
        except Refused as refused:
            if refused.code == "gone":
                forget(folder)
                return "no longer ours"
            if refused.status == 422:
                forget(folder)  # the result makes no sense, and the next try would only send the same one again
            loan.ask("failed", problem={"code": "internal"}, retry=True)
            return f"failed: {refused}"
        except Unreachable:
            return "lost the connection; it goes on from here next time"
        except Exception:
            traceback.print_exc()
            loan.ask("failed", problem={"code": "internal"}, retry=True)
            return "failed: internal"
    forget(folder)
    return "done"


def leftovers() -> list[str]:
    return sorted(folder.name for folder in JOBS.iterdir()) if JOBS.exists() else []


class Worker:
    def __init__(self, api: Api, busy: Callable[[], str | None] = no_room) -> None:
        self.api, self.busy = api, busy
        self.leaving = threading.Event()
        self.bell: str | None = None
        self.look_again = 0.0
        self.quiet: str | None = None

    def leave(self, *_: object) -> None:
        self.leaving.set()
        STOP.request("stopping")

    def rest(self, why: str, seconds: float) -> None:
        if why != self.quiet:
            self.quiet = why
            say(why)
            note("resting", why=why)
        self.leaving.wait(seconds)

    def turn(self) -> None:
        """Ask once, and do the job if there is one."""
        if reason := self.busy():
            self.bell = None
            return self.rest(f"Waiting: {reason}", LOOK_EVERY * 5)
        bell = self.bell if time.monotonic() < self.look_again else None
        try:
            answer = self.api.ask("/claim", bell=bell, keeping=leftovers())
        except (Unreachable, Refused) as error:
            return self.rest(f"The API does not answer as expected: {error}", ASK_EVERY)
        for place in answer["gone"]:
            forget(JOBS / place)
        self.bell = answer["bell"]
        if answer["again_in"] is not None:
            self.look_again = time.monotonic() + answer["again_in"]
        job = answer["job"]
        if not job:
            return self.rest("Waiting for videos", ASK_EVERY_HERE if self.api.here else ASK_EVERY)
        self.quiet, self.bell = None, None
        started = time.monotonic()
        say(f"Job {job['id'][:8]}, try {job['attempt']}")
        ended = "the API stopped answering"
        with suppress(Unreachable, Refused):  # its lease runs out, and the job comes back
            ended = do(self.api, job)
        STOP.clear()
        say(f"Job {job['id'][:8]} {ended} after {duration(time.monotonic() - started)}")

    def run(self) -> None:
        signal.signal(signal.SIGTERM, self.leave)
        signal.signal(signal.SIGINT, self.leave)
        with only_one():
            sandbox.remove_leftovers()
            while not self.leaving.is_set():
                self.turn()
            note("off")


@contextmanager
def only_one() -> Iterator[None]:
    """Two workers would fight for the graphics card. The lock goes away with the process, however it ends."""
    LOCK.parent.mkdir(parents=True, exist_ok=True)
    with LOCK.open("w") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise StepError("There is already a worker running on this computer.") from None
        yield


def describe(now: float | None = None, path: Path = STATUS) -> str:
    """What `dentro status` says."""
    paused = "Paused. `dentro resume` lets it work again.\n" if PAUSED.exists() else ""
    if not path.exists():
        return paused + "The worker has not run yet."
    status = json.loads(path.read_text())
    ago = duration((now or time.time()) - status["since"])
    match status["state"]:
        case "working":
            return f"{paused}Working on `{status['step']}`, {status['share']:.0%} (last change {ago} ago)"
        case "resting":
            return f"{paused}{status['why']}, for {ago}"
    return f"{paused}Off for {ago}"
