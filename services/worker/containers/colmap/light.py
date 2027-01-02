"""Give every picture of a place the same light.

A phone lets in more light in a dark shed than in the yard outside. From the yard the shed is black, and from inside it is
bright. A trainer that takes both for true explains the difference with a black fog at the door. The points the solver
matched tell how much light each picture let in: the same point has to look the same in all of them. They also tell its
colour, which a phone changes on its own as it goes from a window to a lamp.
"""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pycolmap

LUMA = np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
SHRINK = 4  # pictures are measured at a quarter of their size: a point is the average of its surroundings
BLACK, WHITE = 10, 245  # outside of these a pixel only says "darker" or "brighter than this"
MOST_POINTS = 20_000
STEADY = 0.35  # stops between the darkest and the brightest picture that nobody would notice
TINT = 0.15  # the same, for how much the colour of the light changes
MOST_CONTRAST, MOST_COLOUR = 1.8, 2.0  # how much of what evening out takes away is given back, at the most
ROOM = 0.5  # stops a picture has to be from the one that sees furthest before its burnt or black pixels are ignored


def linear(shown: np.ndarray) -> np.ndarray:
    """From what a screen is told, 0 to 1, to the amount of light."""
    return np.where(shown <= 0.04045, shown / 12.92, ((shown + 0.055) / 1.055) ** 2.4)


def shown(light: np.ndarray) -> np.ndarray:
    return np.where(light <= 0.0031308, light * 12.92, 1.055 * np.maximum(light, 1e-9) ** (1 / 2.4) - 0.055)


def exposures(frame: np.ndarray, point: np.ndarray, level: np.ndarray, frames: int, rounds: int = 12) -> np.ndarray:
    """How much light each picture let in, in stops, from `level`: how bright `point` is in `frame`, also in stops.

    Least squares with the unknown brightness of each point taken out, repeated so that reflections and mistaken points
    count less each time.
    """
    _, point = np.unique(point, return_inverse=True)
    points = int(point.max()) + 1 if len(point) else 0
    weight, stops = np.ones(len(level)), np.zeros(frames)
    for _ in range(rounds):
        table = np.zeros((points, frames))
        np.add.at(table, (point, frame), weight)
        per_point = np.maximum(table.sum(1), 1e-9)
        mean = np.bincount(point, weight * level, points) / per_point
        normal = np.diag(table.sum(0)) - table.T @ (table / per_point[:, None])
        right = np.bincount(frame, weight * level, frames) - table.T @ mean
        # A picture that shares no points with the others stays as it is.
        normal[np.diag_indices(frames)] += 1e-3 * max(normal.trace() / frames, 1e-6)
        stops = np.linalg.solve(normal, right)
        left = level - stops[frame]
        left = left - (np.bincount(point, weight * left, points) / per_point)[point]
        weight = 1 / np.maximum(np.abs(left), 0.05)
    return stops - np.median(stops)


def differences(frame: np.ndarray, point: np.ndarray, level: np.ndarray, frames: int) -> tuple[np.ndarray, np.ndarray]:
    """How much light each picture let in, and how much more or less of its red, green and blue, in stops.

    `level` has how bright each point is in each picture: all of it, and its red, its green and its blue.
    """
    stops = exposures(frame, point, level[:, 0], frames)
    colours = np.stack([exposures(frame, point, level[:, c], frames) for c in (1, 2, 3)], 1)
    tint = colours - colours.mean(1, keepdims=True)
    return stops, tint - np.median(tint, 0)


def spread(values: np.ndarray) -> float:
    """How far apart they are, whatever a few of them say."""
    low, high = np.percentile(values, [2, 98], axis=0)
    return float((high - low).max())


def curve(stops: np.ndarray) -> tuple[float, float, float]:
    """The one way of showing the light of the whole place: the picture in the middle, the brightest light and the power.

    Every point keeps a single brightness wherever it is seen from. What was shown in the middle stays there; the more
    the pictures differ, the more the shadows are lifted so that the sun and the shed fit together.
    """
    low, high = np.percentile(stops, [2, 98])
    middle = (low + high) / 2
    brightest = float(shown(np.array(2.0 ** (middle - low))))
    return float(middle), brightest, float(np.log(0.5) / np.log(0.5 / brightest))


def table(stop: float, middle: float, brightest: float, power: float) -> np.ndarray:
    """What each of the 256 values of a picture becomes."""
    light = linear(np.arange(256) / 255) * 2.0 ** (middle - stop)
    return np.clip((np.minimum(shown(light), brightest) / brightest) ** power * 255 + 0.5, 0, 255).astype(np.uint8)


def faded(before: np.ndarray, after: np.ndarray) -> tuple[float, float, float]:
    """What fitting the sun and the shed together took from the pictures: where their middle is, and how much contrast and colour.

    Both have the same pictures, small: one after another, with their rows, their columns and their red, green and blue.
    """
    grey = [pictures @ LUMA for pictures in (before, after)]
    low, high = (np.stack([np.percentile(g, p, axis=(1, 2)) for g in grey]) for p in (10, 90))
    contrast = (high - low).mean(1)
    colour = [np.abs(pictures - g[..., None]).mean() for pictures, g in zip((before, after), grey, strict=True)]
    return (
        float(np.clip(grey[1].mean(), 64, 192)),
        float(np.clip(contrast[0] / max(contrast[1], 1e-3), 1, MOST_CONTRAST)),
        float(np.clip(colour[0] / max(colour[1], 1e-3), 1, MOST_COLOUR)),
    )


def vivid(pixels: np.ndarray, middle: float, contrast: float, colour: float) -> np.ndarray:
    """Gives them back. It is the same for every picture, so that what looked the same in all of them still does.

    The middle, the black and the white stay where they were: nothing is burnt, and nothing goes black.
    """
    levels = np.arange(256, dtype=np.float32)
    below = middle * (np.minimum(levels, middle) / middle) ** contrast
    above = 255 - (255 - middle) * ((255 - np.maximum(levels, middle)) / (255 - middle)) ** contrast
    grey = pixels.astype(np.float32) @ LUMA
    moved = np.interp(grey, levels, np.where(levels < middle, below, above)).astype(np.float32)
    return np.clip(moved[..., None] + (pixels - grey[..., None]) * colour + 0.5, 0, 255).astype(np.uint8)


def measure(model: pycolmap.Reconstruction, folder: Path, workers: int) -> tuple[list, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """How bright the matched points are in each picture, as `differences` wants it. And the pictures, very small."""
    images = sorted((model.image(i) for i in model.reg_image_ids()), key=lambda image: image.name)
    tracks = {i: point.track.length() for i, point in model.points3D.items()}
    kept = set(sorted(tracks, key=tracks.__getitem__, reverse=True)[:MOST_POINTS])
    spots = []
    for image in images:
        seen = [(p.point3D_id, *p.xy) for p in image.points2D if p.has_point3D() and p.point3D_id in kept]
        spots.append(np.array(seen, dtype=np.float64).reshape(-1, 3))

    def one(at: int) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
        pixels = pycolmap.Bitmap.read(folder / images[at].name, True).to_array()
        height, width = pixels.shape[0] // SHRINK, pixels.shape[1] // SHRINK
        blocks = pixels[: height * SHRINK, : width * SHRINK].reshape(height, SHRINK, width, SHRINK, 3)
        small = blocks.mean((1, 3), dtype=np.float32)
        x, y = (spots[at][:, 1] / SHRINK).astype(int), (spots[at][:, 2] / SHRINK).astype(int)
        inside = (x >= 0) & (y >= 0) & (x < width) & (y < height)
        value = small[y[inside], x[inside]]
        useful = (value.min(1) > BLACK) & (value.max(1) < WHITE)
        value = np.column_stack([value @ LUMA, value])[useful]
        points = spots[at][inside, 0][useful].astype(np.int64)
        level = np.log2(linear(value.astype(np.float64) / 255))
        return np.full(len(points), at), points, level, small[None, ::SHRINK, ::SHRINK].astype(np.uint8)

    with ThreadPoolExecutor(workers) as pool:
        found = [np.concatenate(part) for part in zip(*pool.map(one, range(len(images))), strict=True)]
    return images, *found


def even_out(model: pycolmap.Reconstruction, dataset: Path, workers: int) -> dict:
    """Rewrite the pictures of a dataset as if the camera had never changed how much light it let in."""
    folder = dataset / "images"
    images, frame, point, level, small = measure(model, folder, workers)
    if not len(level):
        return {"light_stops": 0.0, "light_tint": 0.0, "light_evened": False}
    stops, tint = differences(frame, point, level, len(images))
    low, high = np.percentile(stops, [2, 98])
    facts = {"light_stops": round(float(high - low), 2), "light_tint": round(spread(tint), 2)}
    facts["light_evened"] = facts["light_stops"] > STEADY or facts["light_tint"] > TINT
    if not facts["light_evened"]:
        return facts
    if facts["light_tint"] <= TINT:
        tint[:] = 0
    middle, brightest, power = curve(stops)
    masks = dataset / "masks"
    masks.mkdir()

    def even(at: int, pixels: np.ndarray) -> np.ndarray:
        return np.stack([table(stops[at] + tint[at, c], middle, brightest, power)[pixels[..., c]] for c in range(3)], -1)

    fade = faded(small, np.stack([even(at, pixels) for at, pixels in enumerate(small)]))
    facts |= {"light_contrast": round(fade[1], 2), "light_colour": round(fade[2], 2)}

    def one(at: int) -> int:
        path, stop = folder / images[at].name, stops[at]
        pixels = pycolmap.Bitmap.read(path, True).to_array()
        # Burnt or black here, but not in a picture that let in less or more light: that one knows better.
        burnt = (pixels.max(2) > WHITE) if stop > low + ROOM else np.zeros(pixels.shape[:2], bool)
        black = (pixels.max(2) < BLACK) if stop < high - ROOM else np.zeros(pixels.shape[:2], bool)
        lost = burnt | black
        bitmap = pycolmap.Bitmap.from_array(vivid(even(at, pixels), *fade))
        bitmap.set_jpeg_quality(95)
        bitmap.write(path)
        if lost.any():
            keep = np.where(lost, 0, 255).astype(np.uint8)
            pycolmap.Bitmap.from_array(np.repeat(keep[..., None], 3, 2)).write(masks / f"{path.stem}.png")
        return int(lost.sum())

    with ThreadPoolExecutor(workers) as pool:
        lost = list(pool.map(one, range(len(images))))
    camera = images[0].camera
    return facts | {"light_ignored": round(sum(lost) / (len(images) * camera.width * camera.height), 4)}
