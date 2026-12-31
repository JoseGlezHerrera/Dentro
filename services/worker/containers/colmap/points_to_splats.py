"""Turn COLMAP's coloured points into a splat file:  points_to_splats.py SPARSE_FOLDER OUT_PLY

Stands in for training wherever there is no graphics card. The scene is rough, but every later step is real.
"""

import sys
from pathlib import Path

import numpy as np
import pycolmap

SH_C0 = 0.28209479177387814
points = list(pycolmap.Reconstruction(sys.argv[1]).points3D.values())
fields = ["x", "y", "z", "nx", "ny", "nz", *(f"f_dc_{i}" for i in range(3)), *(f"f_rest_{i}" for i in range(9))]
fields += ["opacity", *(f"scale_{i}" for i in range(3)), *(f"rot_{i}" for i in range(4))]
data = np.zeros((len(points), len(fields)), "<f4")
data[:, 0:3] = [p.xyz for p in points]
data[:, 6:9] = (np.array([p.color for p in points]) / 255 - 0.5) / SH_C0
data[:, fields.index("opacity")] = np.log(0.95 / 0.05)
data[:, fields.index("scale_0") : fields.index("scale_0") + 3] = np.log(0.02)
data[:, fields.index("rot_0")] = 1
header = ["ply", "format binary_little_endian 1.0", f"element vertex {len(points)}"]
header += [f"property float {name}" for name in fields] + ["end_header", ""]
Path(sys.argv[2]).write_bytes("\n".join(header).encode() + data.tobytes())
