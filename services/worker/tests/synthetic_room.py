"""Render a walk around a textured room whose true camera path is known. With `still`, somebody who only turns.

Runs inside the solver image, writes raw RGB video to stdout:
    WIDTH x HEIGHT, FPS, SECONDS below. No real footage is needed to test the pipeline.
"""

import sys
from functools import partial
from multiprocessing import get_context

import numpy as np

WIDTH, HEIGHT, FPS, SECONDS = 640, 480, 15, 12
FOCAL = 0.785 * WIDTH
ROOM = np.array([4.0, 2.6, 5.0])  # metres: x, height, z
BOXES = [  # low corner, high corner
    ((-0.6, 0.0, -0.4), (0.6, 0.75, 0.4)),
    ((-1.95, 0.0, -2.4), (-1.3, 1.9, -1.9)),
    ((1.2, 0.0, 1.7), (1.95, 1.1, 2.4)),
]


def path(count):
    """One lap and a bit at 1.5 m, facing the middle of the room."""
    turn = np.linspace(0, 2 * np.pi * 1.08, count)
    centers = np.stack([1.45 * np.cos(turn), 1.5 + 0.05 * np.sin(3 * turn), 1.9 * np.sin(turn)], axis=1)
    targets = np.stack([0.4 * np.sin(2 * turn), 0.95 + 0.25 * np.sin(5 * turn), 0.3 * np.cos(turn)], axis=1)
    return centers, targets


def turning(count):
    """The same lap for the eye, and the phone only turns in the hand: every frame can be placed, and to no avail."""
    turn = np.linspace(0, 2 * np.pi * 1.08, count)
    centers = np.array([0.3, 1.5, 0.9]) + 0.08 * np.stack([np.cos(turn), 0.05 * np.sin(7 * turn), np.sin(turn)], axis=1)
    return centers, centers + np.stack([np.cos(turn), -0.25 + 0.15 * np.sin(5 * turn), np.sin(turn)], axis=1)


def texture(rng, size=1024):
    image = np.zeros((size, size, 3))
    for cells, weight in ((8, 0.5), (32, 0.35), (128, 0.35), (512, 0.25)):
        image += weight * np.kron(rng.uniform(-1, 1, (cells, cells, 3)), np.ones((size // cells, size // cells, 1)))
    return np.clip(128 + 95 * image + rng.uniform(-35, 35, 3), 0, 255).astype(np.uint8)


def render(view, faces):
    center, target = view
    forward = (target - center) / np.linalg.norm(target - center)
    right = np.cross(forward, [0.0, 1.0, 0.0])
    right /= np.linalg.norm(right)
    down = np.cross(forward, right)
    u, v = np.meshgrid((np.arange(WIDTH) + 0.5 - WIDTH / 2) / FOCAL, (np.arange(HEIGHT) + 0.5 - HEIGHT / 2) / FOCAL)
    rays = (forward + u[..., None] * right + v[..., None] * down).reshape(-1, 3)
    rays[np.abs(rays) < 1e-9] = 1e-9

    solids = [(np.array([-ROOM[0] / 2, 0, -ROOM[2] / 2]), np.array([ROOM[0] / 2, ROOM[1], ROOM[2] / 2]), True)]
    solids += [(np.array(low), np.array(high), False) for low, high in BOXES]
    nearest = np.full(len(rays), np.inf)
    color = np.zeros((len(rays), 3), np.uint8)
    for index, (low, high, inside) in enumerate(solids):
        a, b = (low - center) / rays, (high - center) / rays
        enter, leave = np.minimum(a, b), np.maximum(a, b)
        hits = leave if inside else enter
        axis = hits.argmin(axis=1) if inside else hits.argmax(axis=1)
        distance = np.take_along_axis(hits, axis[:, None], 1)[:, 0]
        seen = (distance > 0) & (distance < nearest)
        if not inside:
            seen &= distance < leave.min(axis=1)
        point = center + rays[seen] * distance[seen, None]
        axis, positive = axis[seen], np.take_along_axis(rays[seen], axis[seen][:, None], 1)[:, 0] > 0
        across = np.take_along_axis(point, np.array([[2, 1], [0, 2], [0, 1]])[axis], 1)
        texel = (across * 180).astype(int) % 1024
        color[seen] = faces[(index * 6 + axis * 2 + positive) % len(faces), texel[:, 1], texel[:, 0]]
        nearest[seen] = distance[seen]
    return color.reshape(HEIGHT, WIDTH, 3)


if __name__ == "__main__":
    rng = np.random.default_rng(11)
    faces = np.stack([texture(rng) for _ in range(16)])
    views = list(zip(*(turning if "still" in sys.argv else path)(FPS * SECONDS), strict=True))
    with get_context("fork").Pool(10) as pool:
        for frame in pool.imap(partial(render, faces=faces), views, chunksize=4):
            sys.stdout.buffer.write(frame.tobytes())
