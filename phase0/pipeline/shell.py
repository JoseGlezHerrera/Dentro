"""Run external tools with a log on disk and a readable error."""

from __future__ import annotations

import subprocess
from collections import deque
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path

from .errors import StepError


def run(
    command: Sequence[str | Path],
    log: Path,
    *,
    env: Mapping[str, str] | None = None,
    on_line: Callable[[str], None] | None = None,
    what: str,
) -> None:
    """Run at low priority, so the desktop stays usable. Output goes to `log`."""
    log.parent.mkdir(parents=True, exist_ok=True)
    tail: deque[str] = deque(maxlen=12)
    argv = ["nice", "-n", "10", *map(str, command)]
    with log.open("w", buffering=1) as sink:  # line by line, so it can be followed
        try:
            process = subprocess.Popen(
                argv, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, errors="replace", env=env
            )
        except FileNotFoundError as error:
            raise StepError(f"{what}: cannot start {argv[3]}") from error
        try:
            for line in process.stdout:
                sink.write(line)
                tail.append(line.rstrip())
                if on_line:
                    on_line(line.rstrip())
            code = process.wait()
        except BaseException:
            process.terminate()
            process.wait()
            raise
        finally:
            process.stdout.close()
    if code:
        details = "\n".join(f"    {line[:300]}" for line in tail if line)
        raise StepError(f"{what} failed (exit {code}). Log: {log}\n{details}")
