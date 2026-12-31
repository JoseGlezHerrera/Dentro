"""Pick the sharpest frame of every short stretch of video."""

from __future__ import annotations

import json
import math
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from .errors import StepError
from .shell import run
from .state import write_json

PHOTOS = {".jpg", ".jpeg", ".png"}
HDR_TRANSFERS = {"smpte2084", "arib-std-b67"}
MIN_SECONDS, MAX_SECONDS = 10, 300
MIN_PHOTOS = 20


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


def probe(path: Path) -> Video:
    command = [
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-of", "json",
        "-show_entries", "stream=codec_name,width,height,color_transfer:format=duration", str(path),
    ]  # fmt: skip
    done = subprocess.run(command, capture_output=True, text=True, timeout=60)
    try:
        data = json.loads(done.stdout)
        stream = data["streams"][0]
        return Video(
            seconds=float(data["format"]["duration"]),
            width=int(stream["width"]),
            height=int(stream["height"]),
            codec=stream["codec_name"],
            transfer=stream.get("color_transfer", "unknown"),
        )
    except (json.JSONDecodeError, KeyError, IndexError, ValueError) as error:
        raise StepError(f"{path.name} is not a video ffmpeg can read. {done.stderr.strip()}") from error


def check(video: Video) -> None:
    if not MIN_SECONDS <= video.seconds <= MAX_SECONDS:
        raise StepError(
            f"The video lasts {video.seconds:.0f} s; it must be between {MIN_SECONDS} and {MAX_SECONDS} s."
        )
    if video.transfer in HDR_TRANSFERS:
        raise StepError("The video is HDR. Turn HDR off in the camera settings and record it again.")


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
    measured = out / "blur.txt"
    # Sharpness is compared between neighbours, so a small copy is enough and much faster.
    run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-an", "-vf",
         f"{fit(min(960, video.long_side))},blurdetect=block_width=32:block_height=32,"
         f"metadata=print:key=lavfi.blur:file={measured}", "-f", "null", "-"],
        log, what="Measuring sharpness",
    )  # fmt: skip
    samples = parse_blur(measured.read_text())
    measured.unlink()
    chosen = choose(samples, per_second, limit)
    if len(chosen) < MIN_PHOTOS:
        raise StepError(f"Only {len(chosen)} usable frames; at least {MIN_PHOTOS} are needed.")

    images = out / "images"
    images.mkdir()
    picks = one_of([sample.index for sample in chosen])
    run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-an", "-map_metadata", "-1", "-vf",
         f"select='{picks}',{fit(min(side, video.long_side))}:flags=lanczos",
         "-fps_mode", "passthrough", "-q:v", "2", "-start_number", "0", images / "%05d.jpg"],
        log, what="Extracting frames",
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
