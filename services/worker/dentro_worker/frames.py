"""Pick the sharpest frame of every short stretch of video."""

from __future__ import annotations

import json
import math
import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from . import sandbox
from .errors import StepError
from .sandbox import Limits
from .settings import VIDEO_IMAGE
from .state import write_json

PHOTOS = {".jpg", ".jpeg", ".png"}
HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
MIN_SECONDS, MAX_SECONDS = 10, 300
MIN_SIDE, MAX_SIDE = 480, 4096  # pixels: below it is a messaging-app copy, above it is 8K
MIN_PHOTOS = 20
LOOK, READ = Limits(seconds=30, memory="1g", cpus=2), Limits(seconds=600)


@dataclass(frozen=True)
class Sample:
    index: int
    time: float
    blur: float  # higher is blurrier; NaN when there is nothing to measure


@dataclass(frozen=True)
class Video:
    seconds: float
    width: int
    height: int
    codec: str
    transfer: str

    @property
    def long_side(self) -> int:
        return max(self.width, self.height)

    @property
    def short_side(self) -> int:
        return min(self.width, self.height)


def look(path: Path) -> dict:
    """What the file says about itself, read inside the sandbox."""
    arguments = [
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json",
        "-show_entries", "stream=codec_name,width,height,color_transfer:format=duration", "/in/file",
    ]  # fmt: skip
    _, output, problems = sandbox.read(VIDEO_IMAGE, arguments, limits=LOOK, mounts=[(path, "/in/file", "ro")])
    try:
        found = json.loads(output)
        stream = found["streams"][0]
        return stream | {"width": int(stream["width"]), "height": int(stream["height"])} | found["format"]
    except (json.JSONDecodeError, KeyError, IndexError, ValueError) as error:
        raise StepError(f"{path.name} cannot be read. {problems.strip()[:300]}", "not_a_video") from error


def probe(path: Path) -> Video:
    found = look(path)
    try:
        seconds = float(found["duration"])
    except (KeyError, ValueError) as error:
        raise StepError(f"{path.name} is not a video.", "not_a_video") from error
    return Video(seconds, found["width"], found["height"], found["codec_name"], found.get("color_transfer", "unknown"))


def check(video: Video) -> None:
    if not MIN_SECONDS <= video.seconds <= MAX_SECONDS:
        raise StepError(
            f"The video lasts {video.seconds:.0f} s; it must be between {MIN_SECONDS} and {MAX_SECONDS} s.",
            "too_short" if video.seconds < MIN_SECONDS else "too_long",
            seconds=round(video.seconds), shortest=MIN_SECONDS, longest=MAX_SECONDS,
        )  # fmt: skip
    size = {"width": video.width, "height": video.height}
    if video.short_side < MIN_SIDE:
        raise StepError(
            f"{video.width}x{video.height} is too small. Use the original, not a copy sent by chat.",
            "too_small",
            **size,
        )
    if video.long_side > MAX_SIDE:
        raise StepError(f"{video.width}x{video.height} is too large. Record in 4K at most.", "too_large", **size)
    if video.transfer in HDR_TRANSFERS:
        raise StepError("The video is HDR. Turn HDR off in the camera settings and record it again.", "hdr")


FRAME_LINE = re.compile(r"frame:(\d+)\s.*pts_time:(\S+)")
BLUR_LINE = re.compile(r"lavfi\.blur=(\S+)")


def parse_blur(text: str) -> list[Sample]:
    samples, current = [], None
    for line in text.splitlines():
        if found := FRAME_LINE.search(line):
            current = int(found[1]), float(found[2])
        elif current and (found := BLUR_LINE.search(line)):
            samples.append(Sample(*current, float(found[1])))
            current = None
    return samples


def choose(samples: list[Sample], per_second: float, limit: int) -> list[Sample]:
    """Split the video in equal stretches and keep the least blurry frame of each."""
    if not samples:
        return []
    start, end = samples[0].time, samples[-1].time
    wanted = min(limit, max(1, math.ceil((end - start) * per_second)))
    length = (end - start) / wanted or 1.0
    best: dict[int, Sample] = {}
    for sample in samples:
        if math.isnan(sample.blur):
            continue
        slot = min(int((sample.time - start) / length), wanted - 1)
        if slot not in best or sample.blur < best[slot].blur:
            best[slot] = sample
    return [best[slot] for slot in sorted(best)]


def one_of(indices: list[int]) -> str:
    """ffmpeg expression that is true on these frames, given in order.

    It is a balanced tree because ffmpeg refuses a plain sum of a few hundred terms.
    """
    if len(indices) == 1:
        return f"eq(n,{indices[0]})"
    half = len(indices) // 2
    return f"if(lt(n,{indices[half]}),{one_of(indices[:half])},{one_of(indices[half:])})"


def fit(side: int) -> str:
    return f"scale={side}:{side}:force_original_aspect_ratio=decrease:force_divisible_by=2"


def from_video(path: Path, out: Path, log: Path, facts: dict, *, per_second: float, limit: int, side: int) -> None:
    video = probe(path)
    check(video)
    mounts = [(path, "/in/file", "ro"), (out, "/out", "rw")]
    ffmpeg = ["ffmpeg", "-nostdin", "-v", "error", "-i", "/in/file", "-map", "0:v:0", "-map_metadata", "-1"]
    # Sharpness is compared between neighbours, so a small copy is enough and much faster.
    sandbox.run(
        VIDEO_IMAGE,
        [*ffmpeg, "-vf", f"{fit(min(960, video.long_side))},blurdetect=block_width=32:block_height=32,"
         "metadata=print:key=lavfi.blur:file=/out/blur.txt", "-f", "null", "-"],
        log, what="Measuring sharpness", limits=READ, mounts=mounts, blame="not_a_video",
    )  # fmt: skip
    measured = out / "blur.txt"
    samples = parse_blur(measured.read_text())
    measured.unlink()
    chosen = choose(samples, per_second, limit)
    if len(chosen) < MIN_PHOTOS:
        raise StepError(
            f"Only {len(chosen)} usable frames; at least {MIN_PHOTOS} are needed.", "too_few_frames",
            found=len(chosen), needed=MIN_PHOTOS,
        )  # fmt: skip

    images = out / "images"
    images.mkdir()
    picks = one_of([sample.index for sample in chosen])
    sandbox.run(
        VIDEO_IMAGE,
        [*ffmpeg, "-vf", f"select='{picks}',{fit(min(side, video.long_side))}:flags=lanczos",
         "-fps_mode", "passthrough", "-q:v", "2", "-start_number", "0", "/out/images/%05d.jpg"],
        log, what="Extracting frames", limits=READ, mounts=mounts, blame="not_a_video",
    )  # fmt: skip
    written = sorted(p.name for p in images.iterdir())
    if len(written) != len(chosen):
        raise StepError(f"Expected {len(chosen)} frames and got {len(written)}. Log: {log}")
    times = {name: round(sample.time, 3) for name, sample in zip(written, chosen, strict=True)}
    write_json(out / "times.json", times)
    facts |= {
        "source": "video", "video_seconds": round(video.seconds, 1), "video_frames": len(samples),
        "video_size": f"{video.width}x{video.height}", "codec": video.codec, "selected": len(chosen),
    }  # fmt: skip


def from_photos(folder: Path, out: Path, facts: dict) -> None:
    photos = sorted(p for p in folder.iterdir() if p.suffix.lower() in PHOTOS)
    if len(photos) < MIN_PHOTOS:
        raise StepError(f"{folder} has {len(photos)} photos; at least {MIN_PHOTOS} are needed.")
    images = out / "images"
    images.mkdir()
    for photo in photos:
        shutil.copyfile(photo, images / photo.name)
    facts |= {"source": "photos", "selected": len(photos)}


def edge_colours(folder: Path) -> list[str]:
    """Average colour of the top and of the bottom of a dozen photos, as #rrggbb."""
    images = sorted(folder.iterdir())
    every = max(1, len(images) // 12)
    strips = f"select='not(mod(n,{every}))',format=rgb24,split[a][b];[a]crop=iw:ih/8:0:0,scale=1:1:flags=area[top];"
    strips += "[b]crop=iw:ih/8:0:ih*7/8,scale=1:1:flags=area[bottom];[top][bottom]vstack"
    arguments = [
        "ffmpeg", "-nostdin", "-v", "error", "-pattern_type", "glob", "-i", f"/in/*{images[0].suffix}",
        "-vf", strips, "-fps_mode", "passthrough", "-f", "rawvideo", "-pix_fmt", "rgb24", "-",
    ]  # fmt: skip
    code, pixels, problems = sandbox.read(VIDEO_IMAGE, arguments, limits=LOOK, mounts=[(folder, "/in", "ro")])
    if code or not pixels or len(pixels) % 6:
        raise StepError(f"Could not read the colours of {folder}. {problems.strip()[:300]}")
    means = [round(sum(pixels[i::6]) / (len(pixels) // 6)) for i in range(6)]
    return ["#" + bytes(means[:3]).hex(), "#" + bytes(means[3:]).hex()]
