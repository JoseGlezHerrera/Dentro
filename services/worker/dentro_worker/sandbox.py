"""Run a tool in a locked-down container: no network, no privileges, and limits on everything.

Every byte that comes from an upload is only ever opened in here.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from collections import deque
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from .errors import StepError, Stopped

LABEL = "dentro.worker"
CORES = os.cpu_count() or 4


@dataclass(frozen=True)
class Limits:
    seconds: int
    memory: str = "4g"
    cpus: int = max(1, CORES - 4)


class Stop:
    """Lets another thread end whatever is running. One process works on one thing at a time."""

    def __init__(self) -> None:
        self.reason: str | None = None
        self._asked = threading.Event()

    def request(self, reason: str) -> None:
        self.reason = self.reason or reason
        self._asked.set()

    def check(self) -> None:
        if self.reason:
            raise Stopped(self.reason)

    def clear(self) -> None:
        self.reason = None
        self._asked.clear()

    def ends(self, process: subprocess.Popen, name: str) -> None:
        """From now on, stopping ends this container. It may not exist yet when the order comes, so this insists."""

        def watch() -> None:
            while process.poll() is None:
                if self._asked.wait(0.2):
                    remove(name)
                    time.sleep(0.2)

        threading.Thread(target=watch, daemon=True).start()


STOP = Stop()


def alive(process: str) -> str | None:
    """When a process started, which tells it apart from a later one with the same number. None if it is gone."""
    try:
        return Path(f"/proc/{process}/stat").read_text().rpartition(")")[2].split()[19]
    except OSError:
        return None


OWNER = f"{os.getpid()}-{alive('self')}"


def command(
    image: str, name: str, limits: Limits, mounts: Sequence[tuple[Path, str, str]] = (), *,
    device: str = "", env: dict[str, str] | None = None, entrypoint: Sequence[str] = (),
) -> list[str]:  # fmt: skip
    options = [
        "podman", "run", "--rm", f"--name={name}", f"--label={LABEL}={OWNER}", "--pull=never", "--log-driver=none",
        "--network=none", "--read-only", "--cap-drop=all", "--security-opt=no-new-privileges",
        f"--memory={limits.memory}", f"--memory-swap={limits.memory}", f"--cpus={limits.cpus}",
        "--pids-limit=1024", f"--timeout={limits.seconds}", "--tmpfs=/tmp:rw,size=1g",
        "--oom-score-adj=1000",  # if the computer runs out of memory, this goes first, and not what its owner has open
    ]  # fmt: skip
    options += [f"--volume={source}:{target}:{mode},z" for source, target, mode in mounts]
    options += [f"--env={key}={value}" for key, value in (env or {}).items()]
    if device:
        options.append(f"--device={device}")
    if entrypoint:
        options.append(f"--entrypoint={json.dumps([*entrypoint])}")
    return [*options, image]


def remove(name: str) -> None:
    subprocess.run(["podman", "rm", "--force", "--ignore", "--time=0", name], capture_output=True)


def remove_leftovers() -> None:
    """Containers of a process that died keep running on their own. Those of a living one are not ours to touch."""
    listing = ["podman", "ps", "--all", f"--filter=label={LABEL}", "--format=json"]
    for container in json.loads(subprocess.run(listing, capture_output=True, text=True).stdout or "[]"):
        process, _, started = container["Labels"][LABEL].partition("-")
        if not started or alive(process) != started:
            remove(container["Id"])


def require(image: str) -> None:
    if subprocess.run(["podman", "image", "exists", image]).returncode:
        raise StepError(f"The image {image} is missing. Run services/worker/setup.sh first.")


def run(
    image: str,
    arguments: Sequence[object],
    log: Path,
    *,
    what: str,
    limits: Limits,
    mounts: Sequence[tuple[Path, str, str]] = (),
    device: str = "",
    env: dict[str, str] | None = None,
    entrypoint: Sequence[str] = (),
    on_line: Callable[[str], None] | None = None,
    blame: str = "internal",
) -> None:
    """Run at low priority, so the desktop stays usable. Output goes to `log`.

    `blame` is the error code when the tool fails: a tool that opens the upload itself
    fails because of the upload more often than because of us.
    """
    log.parent.mkdir(parents=True, exist_ok=True)
    name = f"dentro-{os.getpid()}-{time.monotonic_ns()}"
    container = command(image, name, limits, mounts, device=device, env=env, entrypoint=entrypoint)
    argv = ["nice", "-n", "10", *container, *map(str, arguments)]
    tail: deque[str] = deque(maxlen=12)
    started = time.monotonic()
    STOP.check()
    with log.open("w", buffering=1) as sink:  # line by line, to follow it
        process = subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace")
        STOP.ends(process, name)
        try:
            for line in process.stdout:
                sink.write(line)
                tail.append(line.rstrip())
                if on_line:
                    on_line(line.rstrip())
            code = process.wait()
        except BaseException:
            remove(name)
            process.wait()
            raise
        finally:
            process.stdout.close()
    STOP.check()
    if code:
        if time.monotonic() - started >= limits.seconds:
            raise StepError(f"{what} took longer than {limits.seconds} s. Log: {log}", "too_slow")
        details = "\n".join(f"    {line[:300]}" for line in tail if line)
        raise StepError(f"{what} failed (exit {code}). Log: {log}\n{details}", blame)


def read(
    image: str, arguments: Sequence[object], *, limits: Limits, mounts: Sequence[tuple[Path, str, str]] = ()
) -> tuple[int, bytes, str]:
    """Exit code, output and errors of a short run."""
    name = f"dentro-{os.getpid()}-{time.monotonic_ns()}"
    argv = [*command(image, name, limits, mounts), *map(str, arguments)]
    STOP.check()
    with subprocess.Popen(argv, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as process:
        STOP.ends(process, name)
        output, errors = process.communicate()
    STOP.check()
    return process.returncode, output, errors.decode(errors="replace")
