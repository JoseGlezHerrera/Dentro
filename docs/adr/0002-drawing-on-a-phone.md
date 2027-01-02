# 2. Drawing on a phone

Date: 2026-12-31. Status: accepted. Made better on 2027-01-02: see the end.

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

## What changed on 2027-01-02

The first real place looked soft on the phone although the trained scene was sharp. Three things were losing detail on the
way, and none of them needed a faster phone.

- **Trimming is followed by more training.** Trimming joins splats that are close, and leaves a blurry copy. Training it for
  12,000 steps more, with the same pictures and without letting it grow, takes about a minute and a half for each version.
  It is still better than training with that limit from the start.
- **The page draws as Brush does.** Brush makes every splat a third of a pixel wider. Spark does too, but also makes small ones
  fainter to make up for it, and the finest ones are what detail is made of (`preBlurAmount: 0.3, blurAmount: 0`).
- **All the pixels when nothing moves.** While the view moves, a phone draws as many pixels as it can keep up with. When it
  stops, which is when people look at things, it draws one picture with all that the screen has, and then it rests.

With less lost on the way, the version for phones goes from 250,000 to 350,000 splats: 4.7 MB. In the first 40 seconds of
the yard's tour the A35 draws it at 44 frames per second, with the page choosing the pixels: see
[the measurements](../measurements/phase-2.md#the-page-on-a-galaxy-a35). Under 33 the page lowers the pixels by itself.

36 pictures of a yard that training never saw, drawn by the page's engine at the phone's size:

| | Closeness | Fine detail in its place | Medium detail |
| --- | --- | --- | --- |
| Moving, as it was | 25.0 dB | 25 % | 48 % |
| Moving, now | **26.9 dB** | **61 %** | **84 %** |
| Still, now, with all the pixels | 26.4 dB | 36 % | 57 % |

The last row is not worse: it is judged against the real picture at its full size, which has more detail to miss. These
figures include [the better map](0013-describe-the-lens-in-full.md).
