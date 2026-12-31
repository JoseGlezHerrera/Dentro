"""Clean the trained splats and write the files the page downloads."""

from __future__ import annotations

import json
import os
import re
import struct
import subprocess
from pathlib import Path

from .errors import StepError
from .frames import probe
from .settings import SPLAT_TRANSFORM
from .shell import run
from .state import write_json

MIN_OPACITY = 0.02
ROAM_RADIUS = 0.8  # metres a visitor may stray from the recorded walk
NEAR = 10.0  # metres around the walk where floaters are looked for
FORMATS = ("spz", "sog")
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


def edge_colours(images: list[Path]) -> list[str]:
    """Average colour of the top and of the bottom of the recording, as #rrggbb."""
    strips = "format=rgb24,split[a][b];[a]crop=iw:ih/8:0:0,scale=1:1:flags=area[top];"
    strips += "[b]crop=iw:ih/8:0:ih*7/8,scale=1:1:flags=area[bottom];[top][bottom]vstack"
    sums = [0] * 6
    sample = images[:: max(1, len(images) // 12)]
    for image in sample:
        command = ["ffmpeg", "-nostdin", "-v", "error", "-i", image, "-vf", strips, "-f", "rawvideo", "-pix_fmt", "rgb24", "-"]
        pixels = subprocess.run(command, capture_output=True, check=True).stdout
        sums = [total + value for total, value in zip(sums, pixels, strict=True)]
    values = [round(total / len(sample)) for total in sums]
    return ["#" + bytes(values[:3]).hex(), "#" + bytes(values[3:]).hex()]


def transform(log: Path, *arguments: object) -> None:
    # DENTRO_SPLAT_GPU picks another adapter ("cpu", or an index from --list-gpus).
    gpu = os.environ.get("DENTRO_SPLAT_GPU")
    chosen = ["--gpu", gpu] if gpu else []
    run([SPLAT_TRANSFORM, "--no-tty", "--overwrite", *chosen, *arguments], log, what="Converting the scene")


def label(splats: int) -> str:
    return f"{splats / 1e6:g}m" if splats >= 1_000_000 else f"{splats // 1000}k"


def publish(
    ply: Path, cameras: Path, out: Path, log: Path, facts: dict, *,
    name: str, title: str, sizes: list[int], floaters: bool, credits: list[dict] | None = None,
) -> None:  # fmt: skip
    if not SPLAT_TRANSFORM.exists():
        raise StepError("splat-transform is missing. Run phase0/setup.sh first.")
    work = out / "work"
    work.mkdir()
    clean = work / "clean.ply"
    filters = ["--filter-nan", "--filter-value", f"opacity,gt,{MIN_OPACITY}"]
    walk = json.loads(cameras.read_text())
    transform(log.with_name("publish-clean.log"), ply, *filters, clean)
    if floaters:
        near, far = work / "near.ply", work / "far.ply"
        close, distant = split_near(clean, walk["frames"], near, far)
        if close:
            background = [far] if distant else []
            transform(log.with_name("publish-floaters.log"), near, "--filter-floaters", *background, clean)
    total = count_splats(clean)

    variants = []
    for size in sorted({min(size, total) for size in sizes}):
        source = clean
        if size < total:
            source = work / f"{size}.ply"
            transform(log.with_name(f"publish-{label(size)}.log"), clean, source, "--decimate", size)
        splats = count_splats(source)
        for extension in FORMATS:
            file = out / f"{label(size)}.{extension}"
            transform(log.with_name(f"publish-{label(size)}-{extension}.log"), source, file)
            variants.append({"file": file.name, "format": extension, "splats": splats, "bytes": file.stat().st_size})
    for file in work.iterdir():
        file.unlink()
    work.rmdir()

    frames = [{"p": frame["p"], "q": frame["q"]} for frame in walk["frames"]]
    images = sorted((cameras.parent / "dataset" / "images").iterdir())
    shown = probe(images[0])
    scene = {"name": name, "title": title, "fovY": walk["fovY"], "aspect": round(shown.width / shown.height, 4)}
    scene |= {"backdrop": edge_colours(images), "roamRadius": ROAM_RADIUS, "credits": credits or []}
    write_json(out / "scene.json", scene | {"variants": variants, "frames": frames})
    facts |= {"trained_splats": count_splats(ply), "clean_splats": total, "variants": variants}
