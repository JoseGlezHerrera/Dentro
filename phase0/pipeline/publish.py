"""Clean the trained splats and write the files the page downloads."""

from __future__ import annotations

import json
import os
import re
from pathlib import Path

from .errors import StepError
from .settings import SPLAT_TRANSFORM
from .shell import run
from .state import write_json

MIN_OPACITY = 0.02
ROAM_RADIUS = 0.8  # metres a visitor may stray from the recorded walk
FORMATS = ("spz", "sog")
VERTICES = re.compile(rb"element vertex (\d+)")


def count_splats(ply: Path) -> int:
    with ply.open("rb") as file:
        found = VERTICES.search(file.read(4096))
    if not found:
        raise StepError(f"{ply} is not a splat file")
    return int(found[1])


def transform(log: Path, *arguments: object) -> None:
    # DENTRO_SPLAT_GPU picks another adapter ("cpu", or an index from --list-gpus).
    gpu = os.environ.get("DENTRO_SPLAT_GPU")
    chosen = ["--gpu", gpu] if gpu else []
    run([SPLAT_TRANSFORM, "--no-tty", "--overwrite", *chosen, *arguments], log, what="Converting the scene")


def label(splats: int) -> str:
    return f"{splats / 1e6:g}m" if splats >= 1_000_000 else f"{splats // 1000}k"


def publish(
    ply: Path, cameras: Path, out: Path, log: Path, facts: dict, *,
    name: str, title: str, sizes: list[int], floaters: bool,
) -> None:  # fmt: skip
    if not SPLAT_TRANSFORM.exists():
        raise StepError("splat-transform is missing. Run phase0/setup.sh first.")
    work = out / "work"
    work.mkdir()
    clean = work / "clean.ply"
    filters = ["--filter-nan", "--filter-value", f"opacity,gt,{MIN_OPACITY}"]
    transform(log.with_name("publish-clean.log"), ply, *filters, *(["--filter-floaters"] if floaters else []), clean)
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

    walk = json.loads(cameras.read_text())
    frames = [{"p": frame["p"], "q": frame["q"]} for frame in walk["frames"]]
    scene = {"name": name, "title": title, "fovY": walk["fovY"], "roamRadius": ROAM_RADIUS}
    write_json(out / "scene.json", scene | {"variants": variants, "frames": frames})
    facts |= {"trained_splats": count_splats(ply), "clean_splats": total, "variants": variants}
