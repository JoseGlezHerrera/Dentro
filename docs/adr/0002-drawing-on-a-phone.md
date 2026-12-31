# 2. Drawing on a phone

Date: 2026-12-31. Status: accepted for phase 0.

## Context

About 250,000 splats is what the Galaxy A35 draws at 30 frames per second. The same living room scored
29.6 dB in an offline renderer and 26.3 dB on the page, so quality was being lost while drawing, not training.

## Decision

- **Sort splats by depth**, as Brush does while it trains (`sortRadial: false`). Spark sorts by distance unless told
  otherwise.
- **Train the full scene, then trim it to 250,000 splats.** Training with that limit from the start scored well in
  Brush, but on the page it left stains in some views (19.1 dB in the worst one).
- **No level of detail for now.** With the same number of splats it looked blurrier, and it took 3.4 s longer to
  open on the desktop.

29 frames of the living room that training never saw, drawn by Spark at the phone's resolution and compared with the
real ones (PSNR, higher is better):

| Version | By distance | By depth |
| --- | --- | --- |
| 250,000 splats, trimmed | 25.6 dB | **26.9 dB** |
| 250,000 splats, trained with that limit | 25.1 dB | 26.5 dB |
| 1,050,000 splats, level of detail down to 250,000 | 24.9 dB | 26.4 dB |
| 1,050,000 splats, level of detail down to 400,000 | 25.9 dB | 27.6 dB |
| 1,050,000 splats | 26.3 dB | 28.3 dB |

## Consequences

- It costs no speed: Spark sorts again whenever the view moves or turns, with either order. The A35 numbers in
  `docs/measurements/phase-0.md` were taken with depth.
- Longer training pays off: 30,000 steps scored 1.1 dB more than 12,000 on the same room.
