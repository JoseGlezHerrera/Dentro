"""Compare solved cameras with the true path of the synthetic room. Runs in the solver image.

    python check_room.py CAMERAS_JSON TIMES_JSON
"""

import json
import sys
from pathlib import Path

import numpy as np

from synthetic_room import FPS, HEIGHT, FOCAL, SECONDS, path


def similarity(source, target):
    """Least-squares scale, rotation and shift from source to target (Umeyama)."""
    a, b = source - source.mean(0), target - target.mean(0)
    u, s, vt = np.linalg.svd(b.T @ a)
    d = np.diag([1, 1, np.sign(np.linalg.det(u @ vt))])
    rotation = u @ d @ vt
    scale = np.trace(np.diag(s) @ d) / (a**2).sum()
    return scale, rotation, target.mean(0) - scale * rotation @ source.mean(0)


def main() -> int:
    cameras = json.loads(Path(sys.argv[1]).read_text())
    times = json.loads(Path(sys.argv[2]).read_text())
    truth, _ = path(FPS * SECONDS)
    names = [frame["name"] for frame in cameras["frames"]]
    found = np.array([frame["p"] for frame in cameras["frames"]])
    real = truth[[round(times[name] * FPS) for name in names]]

    scale, rotation, shift = similarity(found, real)
    error = np.linalg.norm(scale * found @ rotation.T + shift - real, axis=1)
    tilt = np.degrees(np.arccos(np.clip(rotation[1, 1], -1, 1)))
    fov = 2 * np.degrees(np.arctan(HEIGHT / 2 / FOCAL))
    checks = {
        "frames placed": (len(names) / len(times), lambda v: v >= 0.95),
        "path error, rms (cm)": (100 * np.sqrt((error**2).mean()), lambda v: v < 2),
        "scale found / true": (1 / scale, lambda v: 0.9 < v < 1.1),
        "tilt (degrees)": (tilt, lambda v: v < 1.5),
        "camera height (m)": (np.median(found[:, 1]), lambda v: 1.35 < v < 1.65),
        "field of view error (degrees)": (abs(cameras["fovY"] - fov), lambda v: v < 1.5),
    }
    failed = 0
    for name, (value, ok) in checks.items():
        failed += not ok(value)
        print(f"  {'ok ' if ok(value) else 'BAD'} {name}: {value:.3f}")
    return int(failed > 0)


if __name__ == "__main__":
    raise SystemExit(main())
