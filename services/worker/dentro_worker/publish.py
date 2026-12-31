"""Clean the trained splats and write the files the page downloads."""

from __future__ import annotations

import json
import re
import struct
from pathlib import Path

from . import sandbox
from .errors import StepError
from .frames import edge_colours, look
from .sandbox import Limits
from .settings import CACHE, GPU_DEVICE, GPU_IMAGE, SPLAT_GPU
from .state import write_json

MIN_OPACITY = 0.02
LIGHT = 100_000  # up to these splats, a version is only for the first seconds: it goes without changing shine
ROAM_RADIUS = 0.8  # metres a visitor may stray from the recorded walk
NEAR = 10.0  # metres around the walk where floaters are looked for
VERTICES = re.compile(rb"element vertex (\d+)")


def count_splats(ply: Path) -> int:
    with ply.open("rb") as file:
        found = VERTICES.search(file.read(4096))
    if not found:
        raise StepError(f"{ply} is not a splat file")
    return int(found[1])


def split_near(ply: Path, frames: list[dict], near: Path, far: Path) -> tuple[int, int]:
    """Separate what surrounds the walk from the sky and the background, and count both.

    The floater filter scans the whole volume in 5 cm steps, and a few sky splats
    can stretch that volume past a kilometre.
    """
    header = b""
    with ply.open("rb") as file:
        while not header.endswith(b"end_header\n"):
            line = file.readline()
            if not line:
                raise StepError(f"{ply} is not a splat file")
            header += line
        rows = file.read()
    fields = re.findall(rb"property (\w+) (\w+)", header)
    names = [name for _, name in fields]
    if {kind for kind, _ in fields} != {b"float"} or names[:3] != [b"x", b"y", b"z"]:
        raise StepError(f"{ply} has an unexpected layout")
    width = 4 * len(fields)
    (ax, bx), (ay, by), (az, bz) = (
        (min(f["p"][i] for f in frames) - NEAR, max(f["p"][i] for f in frames) + NEAR) for i in range(3)
    )
    groups: tuple[list[bytes], list[bytes]] = ([], [])
    for i, (x, y, z) in enumerate(struct.iter_unpack(f"<3f{width - 12}x", rows)):
        inside = ax <= x <= bx and ay <= y <= by and az <= z <= bz
        groups[0 if inside else 1].append(rows[i * width : (i + 1) * width])
    for path, group in zip((near, far), groups, strict=True):
        path.write_bytes(re.sub(rb"element vertex \d+", b"element vertex %d" % len(group), header) + b"".join(group))
    return len(groups[0]), len(groups[1])


class Converter:
    """splat-transform in the sandbox. Sees the trained splats in /in and writes in /out."""

    def __init__(self, source: Path, out: Path, log: Path) -> None:
        CACHE.mkdir(parents=True, exist_ok=True)
        self.mounts = [(source, "/in", "ro"), (out, "/out", "rw"), (CACHE, "/cache", "rw")]
        self.log = log
        self.device = "" if SPLAT_GPU == "cpu" else GPU_DEVICE
        self.options = ["--no-tty", "--overwrite", *(["--gpu", SPLAT_GPU] if SPLAT_GPU else [])]

    def __call__(self, step: str, *arguments: object) -> None:
        sandbox.run(
            GPU_IMAGE, ["node", "/opt/splats/node_modules/.bin/splat-transform", *self.options, *arguments],
            self.log.with_name(f"{self.log.stem}-{step}.log"), what="Converting the scene",
            limits=Limits(seconds=900, memory="12g"), mounts=self.mounts, device=self.device,
        )  # fmt: skip


def label(splats: int) -> str:
    return f"{splats / 1e6:g}m" if splats >= 1_000_000 else f"{splats // 1000}k"


def versions(sizes: tuple[int, ...], total: int) -> list[int]:
    """How many splats each version gets. Those that would share a name are one: 250,000 out of 250,400 saves nothing."""
    return [*{label(size): size for size in sorted(min(size, total) for size in sizes)}.values()]


def publish(
    ply: Path, cameras: Path, out: Path, log: Path, facts: dict, *,
    name: str, title: str, sizes: tuple[int, ...], formats: tuple[str, ...], floaters: bool,
    credits: list[dict] | None = None,
) -> None:  # fmt: skip
    sandbox.require(GPU_IMAGE)
    transform = Converter(ply.parent, out, log)
    work = out / "work"
    work.mkdir()
    clean = work / "clean.ply"
    filters = ["--filter-nan", "--filter-value", f"opacity,gt,{MIN_OPACITY}"]
    walk = json.loads(cameras.read_text())
    transform("clean", f"/in/{ply.name}", *filters, "/out/work/clean.ply")
    if floaters:
        close, distant = split_near(clean, walk["frames"], work / "near.ply", work / "far.ply")
        if close:
            background = ["/out/work/far.ply"] if distant else []
            transform("floaters", "/out/work/near.ply", "--filter-floaters", *background, "/out/work/clean.ply")
    total = count_splats(clean)

    variants = []
    for size in versions(sizes, total):
        source = clean
        if size < total:
            source = work / f"{size}.ply"
            transform(label(size), "/out/work/clean.ply", f"/out/work/{size}.ply", "--decimate", size)
        splats = count_splats(source)
        for extension in formats:
            file = out / f"{label(size)}.{extension}"
            plain = ["--filter-harmonics", 0] if size <= LIGHT and size < total else []
            transform(f"{label(size)}-{extension}", f"/out/work/{source.name}", *plain, f"/out/{file.name}")
            variants.append({"file": file.name, "format": extension, "splats": splats, "bytes": file.stat().st_size})
    for file in work.iterdir():
        file.unlink()
    work.rmdir()

    frames = [{"p": frame["p"], "q": frame["q"]} for frame in walk["frames"]]
    images = cameras.parent / "dataset" / "images"
    shown = look(min(images.iterdir()))
    scene = {"name": name, "title": title, "fovY": walk["fovY"], "aspect": round(shown["width"] / shown["height"], 4)}
    scene |= {"backdrop": edge_colours(images), "roamRadius": ROAM_RADIUS, "credits": credits or []}
    write_json(out / "scene.json", scene | {"variants": variants, "frames": frames})
    facts |= {"trained_splats": count_splats(ply), "clean_splats": total, "variants": variants}
