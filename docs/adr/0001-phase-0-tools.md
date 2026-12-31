# 1. Tools for phase 0

Date: 2026-12-30, updated 2026-12-31 with the first results. Status: accepted for phase 0.

## Context

Phase 0 has to turn a phone video into a scene that opens on a mid-range Android phone, on a desktop
with an AMD RX 6900 XT and an immutable system. Everything must be free, usable commercially and
installed without touching the system.

## Decision

| Step | Tool | Licence |
| --- | --- | --- |
| Sharp frames | ffmpeg 9.0.3. Since phase 1, our own small build in a container (see 4) | LGPL |
| Camera positions | COLMAP 4.2.1, `pycolmap` wheel, CPU only, in a container | BSD-3-Clause |
| Training | Brush, commit `f0c682c` (2026-12-22), built in a container | Apache-2.0 |
| Cleaning, SPZ and SOG | splat-transform 3.13.1 | MIT |
| Page | Three.js 0.188.0 and Spark 2.5.0 | MIT |
| Fallback trainer, not installed | Spirula Studio, as a separate process | GPL-3.0 |

- **Brush from a commit, not from its last release.** Release 0.3.0 (September 2025) draws part of its
  training choices from an unseeded generator, so equal runs differ
  ([issue 525](https://github.com/ArthurBrussee/brush/issues/525)). The pinned commit seeds it. Two
  runs differed by 0.02 dB at most on two phone videos, and by 0.5 dB on a set of 128 photos. One is the default,
  because a second one doubles the time; `--runs 2` keeps the better of two.
- **The global mapper by default.** On five captures it placed as many frames as the incremental one, or
  more: 283 against 186 of 285 in a living room, 78 against 66 of 78 around a car. `--mapper both` compares.
- **The COLMAP wheel, not a full build.** COLMAP bundles SiftGPU, whose licence only allows non-profit use,
  and LSD, which is AGPL. The wheel leaves SiftGPU out. It also lacks ALIKED, which copes better with plain
  walls. If rooms fail, the next step is our own build with ONNX on, and OpenGL, the GUI and LSD off.
- **COLMAP 4.2.1 and not 4.2.0**, which had a regression in the global mapper.
- **The solver already ran without network, privileges or a writable root.** Since phase 1, so does everything else.

## Consequences

- Camera solving uses the processor only, so it can run while the graphics card is busy.
- Scale is a guess: it assumes the phone was held at a given height above the floor.
- Brush has to be compiled once, which takes about six minutes.
