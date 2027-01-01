"""Pure geometry used to turn a raw COLMAP model into an upright, roughly metric scene.

World convention after alignment: +Y up, floor at y = 0, first camera looking along -Z.
Camera axes follow COLMAP: x right, y down, z forward.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

# Below this ratio the right-hand axes barely turn, so "horizontal" is not observable.
MIN_TURN_RATIO = 0.02
# Lenses to try, compared with the one that is supposed. The virtual phone's comes out as 1.0, and a Galaxy A35's as 1.2.
LENSES = (0.5, 0.6, 0.7, 0.8, 0.9, 1.0, 1.1, 1.2, 1.35, 1.5, 1.75, 2.0)
# How far the middle of the lens may be from the middle of the picture along its short side, in long sides. Phones cut a 4:3
# picture to the shape of a video, 16:9. From its middle that leaves it at 0, and from one of its edges at 0.094.
MIDDLES = (0.0, -0.094, 0.094)
# With fewer pictures than this that share anything, there is nothing to tell from.
FEWEST = 8


@dataclass(frozen=True)
class Alignment:
    scale: float
    rotation: np.ndarray  # 3x3, new_from_old
    translation: np.ndarray  # 3
    scale_is_estimated: bool

    def apply(self, points: np.ndarray) -> np.ndarray:
        return self.scale * points @ self.rotation.T + self.translation


def estimate_up(world_to_cam: np.ndarray) -> np.ndarray:
    """Find the up direction from N world-to-camera rotations (N x 3 x 3).

    People hold a phone level, so its right axis stays horizontal even when they
    tilt it up or down. Up is the direction those axes have least in common with.
    """
    right = world_to_cam[:, 0, :]
    mean_up = -world_to_cam[:, 1, :].mean(axis=0)
    eigenvalues, eigenvectors = np.linalg.eigh(right.T @ right)
    if eigenvalues[1] < MIN_TURN_RATIO * eigenvalues[2]:
        horizontal = eigenvectors[:, 2]
        up = mean_up - (mean_up @ horizontal) * horizontal
    else:
        up = eigenvectors[:, 0]
        if up @ mean_up < 0:
            up = -up
    norm = np.linalg.norm(up)
    if not np.isfinite(norm) or norm < 1e-9:
        raise ValueError("cannot tell which way is up from these cameras")
    return up / norm


def estimate_floor(point_heights: np.ndarray, camera_heights: np.ndarray) -> float | None:
    """Height of the lowest well-populated level under the cameras, or None."""
    camera_level = float(np.median(camera_heights))
    below = point_heights[point_heights < camera_level]
    if below.size < 50:
        return None
    return float(np.percentile(below, 5))


def align(
    world_to_cam: np.ndarray,
    centers: np.ndarray,
    points: np.ndarray,
    camera_height: float,
) -> Alignment:
    """Upright the scene and scale it so the camera sits `camera_height` above the floor."""
    up = estimate_up(world_to_cam)
    forward = world_to_cam[0, 2, :]
    forward = forward - (forward @ up) * up
    if np.linalg.norm(forward) < 1e-6:  # first camera looks straight up or down
        seed = np.eye(3)[int(np.argmin(np.abs(up)))]
        forward = seed - (seed @ up) * up
    back = -forward / np.linalg.norm(forward)
    rotation = np.stack([np.cross(up, back), up, back])

    turned_centers = centers @ rotation.T
    turned_points = points @ rotation.T
    camera_level = float(np.median(turned_centers[:, 1]))
    floor = estimate_floor(turned_points[:, 1], turned_centers[:, 1]) if len(points) else None

    if floor is not None and camera_level - floor > 1e-9:
        scale, estimated = camera_height / (camera_level - floor), True
    else:
        spread = float(np.linalg.norm(np.ptp(turned_centers, axis=0)))
        scale, estimated = (4.0 / spread if spread > 1e-9 else 1.0), False
        floor = camera_level - camera_height / scale

    middle = np.median(turned_centers, axis=0)
    translation = -scale * np.array([middle[0], floor, middle[2]])
    return Alignment(scale, rotation, translation, estimated)


def viewer_quaternion(world_to_cam: np.ndarray) -> np.ndarray:
    """Camera orientation as an x, y, z, w quaternion with OpenGL axes (y up, -z forward)."""
    m = world_to_cam.T @ np.diag([1.0, -1.0, -1.0])
    trace = np.trace(m)
    if trace > 0:
        s = 2.0 * np.sqrt(trace + 1.0)
        q = [(m[2, 1] - m[1, 2]) / s, (m[0, 2] - m[2, 0]) / s, (m[1, 0] - m[0, 1]) / s, s / 4]
    else:
        i = int(np.argmax(np.diag(m)))
        j, k = (i + 1) % 3, (i + 2) % 3
        s = 2.0 * np.sqrt(max(1.0 + m[i, i] - m[j, j] - m[k, k], 1e-12))
        q = [0.0, 0.0, 0.0, (m[k, j] - m[j, k]) / s]
        q[i], q[j], q[k] = s / 4, (m[j, i] + m[i, j]) / s, (m[k, i] + m[i, k]) / s
    q = np.asarray(q)
    return q / np.linalg.norm(q)


def choose_pairs(count: int, overlap: int, key_every: int) -> list[tuple[int, int]]:
    """Pairs to match: close neighbours in time, plus every pair of sparse key frames.

    The key frames are what closes the loop when the walk returns to its start.
    """
    pairs = {(i, j) for i in range(count) for j in range(i + 1, min(i + overlap + 1, count))}
    keys = range(0, count, key_every)
    pairs.update((i, j) for i in keys for j in keys if i < j)
    return sorted(pairs)


def leftover(a: np.ndarray, b: np.ndarray, lens: float) -> np.ndarray:
    """How far a typical thing is from where it should be, once the turn between two pictures is undone. One per pair.

    `a` and `b` (pairs x things x 2) are where the same things are in both pictures, from the middle. Everything is in
    long sides of the picture: `lens`, which is its focal length, and the answer too.
    """
    p, q = (np.concatenate([seen / lens, np.ones((*seen.shape[:2], 1))], axis=2) for seen in (a, b))
    p, q = (rays / np.linalg.norm(rays, axis=2, keepdims=True) for rays in (p, q))
    weights = np.ones(p.shape[:2])
    for _ in range(6):  # the turn that suits most things, whatever the rest of them do
        u, _, vt = np.linalg.svd(np.einsum("ntj,nt,ntk->njk", q, weights, p))
        u[:, :, 2] *= np.sign(np.linalg.det(u @ vt))[:, None]
        turned = np.einsum("njk,ntk->ntj", u @ vt, p)
        off = np.linalg.norm(lens * turned[..., :2] / np.maximum(turned[..., 2:], 0.05) - b, axis=2)
        weights = 1 / np.maximum(off, 1e-4)
    return np.median(off, axis=1)


def shift(pairs: np.ndarray, a: np.ndarray, b: np.ndarray, lens: float, short: int = 0) -> float | None:
    """How much things move in the pictures besides turning, in thousandths of the long side. None if there is no telling.

    To somebody who turns on the spot everything turns at once. To somebody who walks, what is near moves more than what is
    far, and nothing else tells how far things are. This has to be known before looking for positions: without it the
    solver finds some all the same, and they mean nothing.

    `pairs` (N x 2) says which pictures, and `a` and `b` where the same things are in each. `lens` is only a guess, because
    phones crop the picture to steady it, and not always from its middle: what counts is whether there is any lens, and any
    place for its middle along the `short` side (0 across, 1 down), with which turning explains it all.
    """
    pictures = np.unique(pairs)
    if len(pictures) < FEWEST:
        return None

    def unexplained(lens: float, middle: float) -> float:
        aside = np.array([middle, 0.0] if short == 0 else [0.0, middle])
        left = leftover(a - aside, b - aside, lens)
        # A wrong match can spoil one pair, so a picture says what it says with three others.
        each = [np.sort(left[(pairs == picture).any(axis=1)])[-3:][0] for picture in pictures]
        return float(np.percentile(each, 75))

    return 1000 * min(unexplained(lens * times, middle) for times in LENSES for middle in MIDDLES)
