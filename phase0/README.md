# Phase 0: is it impressive?

One command turns a video of a place into a scene, and a local page opens it on a phone.

```bash
phase0/setup.sh                              # once: builds COLMAP and Brush, installs the rest
phase0/dentro doctor                         # is everything in place?
phase0/dentro build ~/Vídeos/dentro/salon.mp4
phase0/dentro serve salon --phone            # phone plugged in by USB, debugging on
phase0/dentro measure                        # frame rate of every variant on that phone
phase0/dentro report                         # writes docs/measurements/phase-0.md
```

`build` runs four steps: `frames`, `cameras`, `train` and `publish`. If it stops, the same command
resumes at the step it was on. Only `train` needs the graphics card, and it refuses to start while a game
is using it. `--until cameras` does everything before it.

Footage by somebody else needs a licence that allows public use, and usually a credit on the page.
`--credit TEXT LINK` adds one; repeat it for the author and the licence. See `docs/demo-scenes.md`.

Scenes, videos and binaries live in `~/.local/share/dentro`, outside the repo. Set `DENTRO_DATA` to move them.

## Tests

```bash
phase0/tests/run.sh
BROWSER="flatpak run com.brave.Browser" phase0/tests/run.sh   # also uses the page like a visitor
```

They need no graphics card and no real footage. A synthetic room with a known camera path checks the solver
against the truth, and a stand-in for Brush covers the rest of the pipeline without training.
