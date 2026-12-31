"""Who is using the graphics card. This desktop is also for playing, and playing comes first."""

from __future__ import annotations

import os
import re
import threading
from collections import defaultdict
from collections.abc import Iterator
from contextlib import suppress
from pathlib import Path

from .errors import StepError

NEEDED_VRAM_MB = 8000
# A desktop with a browser and a chat open keeps every program below this. Games start above it.
GAME_VRAM_MB = 1200
CLIENT = re.compile(r"^drm-client-id:\s*(\d+)", re.MULTILINE)
VRAM = re.compile(r"^drm-(?:total|memory)-vram:\s*(\d+) KiB", re.MULTILINE)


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


def require_free() -> None:
    vram = read_vram()
    if vram and vram[1] - vram[0] < NEEDED_VRAM_MB:
        raise StepError(
            f"Only {vram[1] - vram[0]} MB of video memory are free and training needs {NEEDED_VRAM_MB}. "
            "Close the game (or whatever is using the card) and run the same command again: it resumes here.",
            "busy",
        )


def card_files(process: Path) -> Iterator[str]:
    """What the kernel says about each connection of a program to the graphics card."""
    try:
        numbers = os.listdir(process / "fd")  # noqa: PTH208  # thousands of files every few seconds
    except OSError:  # it ended, or it belongs to somebody else
        return
    for number in numbers:
        # A game opens and closes files all the time. One that is gone says nothing about the rest.
        with suppress(OSError):
            if os.readlink(process / "fd" / number).startswith("/dev/dri/"):  # noqa: PTH115
                yield (process / "fdinfo" / number).read_text()


def is_ours(process: Path) -> bool:
    """Our containers train on the card too. Games may also run in containers, so the name counts."""
    try:
        return "libpod" in (process / "cgroup").read_text() and (process / "comm").read_text().strip() in {
            "brush-cli",
            "node",
            "node-26",
        }
    except OSError:
        return False


def vram_by_process(proc: Path = Path("/proc")) -> dict[str, int]:
    """MB of video memory each program holds, without ours. Sees this user's programs only."""
    held: dict[str, int] = defaultdict(int)
    for process in proc.glob("[0-9]*"):
        clients: dict[str, int] = {}
        for text in card_files(process):
            if (client := CLIENT.search(text)) and (vram := VRAM.search(text)):
                clients[client[1]] = int(vram[1])
        with suppress(OSError):
            if clients and not is_ours(process):
                held[(process / "comm").read_text().strip()] += sum(clients.values()) >> 10
    return dict(held)


def game(held: dict[str, int] | None = None) -> str | None:
    """The program that looks like a game, or None when the card is free for us."""
    held = vram_by_process() if held is None else held
    heavy = {name: mb for name, mb in held.items() if mb >= GAME_VRAM_MB}
    return max(heavy, key=heavy.__getitem__) if heavy else None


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
