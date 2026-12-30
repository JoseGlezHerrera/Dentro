"""Remembers which steps of a scene are done, so an interrupted run resumes."""

from __future__ import annotations

import json
import os
import shutil
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

STEPS = ("frames", "cameras", "train", "publish")


def write_json(path: Path, data: object) -> None:
    """Replace the file in one move, so a crash never leaves half of it."""
    path.parent.mkdir(parents=True, exist_ok=True)
    partial = path.with_name(path.name + ".partial")
    partial.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    os.replace(partial, path)


class Scene:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.file = root / "steps.json"
        self.steps: dict[str, dict] = json.loads(self.file.read_text()) if self.file.exists() else {}

    def path(self, step: str) -> Path:
        return self.root / step

    def log(self, step: str) -> Path:
        return self.root / "logs" / f"{step}.log"

    def facts(self, step: str) -> dict:
        return self.steps.get(step, {}).get("facts", {})

    def is_done(self, step: str, params: dict) -> bool:
        entry = self.steps.get(step)
        return bool(entry) and entry["params"] == params and self.path(step).is_dir()

    def forget(self, step: str) -> None:
        """Drop a step and everything built on top of it."""
        for later in STEPS[STEPS.index(step) :]:
            self.steps.pop(later, None)
        write_json(self.file, self.steps)

    @contextmanager
    def working(self, step: str, params: dict) -> Iterator[tuple[Path, dict]]:
        """Work in a side folder and swap it in only when the step succeeds."""
        self.forget(step)
        partial = self.root / f"{step}.partial"
        if partial.exists():
            shutil.rmtree(partial)
        partial.mkdir(parents=True)
        facts: dict = {}
        started = time.monotonic()
        yield partial, facts
        final = self.path(step)
        if final.exists():
            shutil.rmtree(final)
        partial.rename(final)
        self.steps[step] = {
            "params": params,
            "seconds": round(time.monotonic() - started, 1),
            "finished": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
            "facts": facts,
        }
        write_json(self.file, self.steps)
