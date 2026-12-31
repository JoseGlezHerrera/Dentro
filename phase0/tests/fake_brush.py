#!/usr/bin/env python3
"""Takes Brush's options and writes a scene without training or touching the graphics card."""

import subprocess
import sys
from pathlib import Path

TESTS = Path(__file__).resolve().parent
pairs = [word for word in sys.argv[2:] if word != "--eval-save-to-disk"]
options = dict(zip(pairs[::2], pairs[1::2], strict=True))
target = Path(options["--export-path"]) / options["--export-name"]
with target.open("wb") as out:
    subprocess.run(
        ["podman", "run", "--rm", "--network=none", "--read-only", "--cap-drop=all", "--security-opt=label=disable",
         f"--volume={TESTS}:/tests:ro", f"--volume={sys.argv[1]}:/data:ro", "--entrypoint=python",
         "localhost/dentro-colmap:4.2.1", "/tests/points_to_splats.py", "/data/sparse/0"],
        stdout=out, check=True,
    )  # fmt: skip
print("[INFO] Refine iter 200, 12345 splats.")
if "--eval-split-every" in options:
    print(f"[INFO] Eval iter 1: PSNR {20 + int(options['--seed'])}.5, ssim 0.9")
