# Worker

Turns a video of a place into a scene you can walk around. It runs on a computer with a graphics card, asks the API for
work and never listens on any port.

```bash
services/worker/setup.sh      # once: builds the containers, about 7 minutes
./dentro doctor               # is everything in place?
```

## Working for the API

Write its address and token in `~/.config/dentro/worker.env`, and keep that file to yourself (`chmod 600`):

```
DENTRO_API=https://...
DENTRO_WORKER_TOKEN=...
```

```bash
./dentro work                 # takes jobs until it is stopped
./dentro pause                # stops now: the job goes back to the queue, and finished steps are kept
./dentro resume
./dentro status
```

It also makes way by itself: while a program holds more than 1.2 GB of video memory, which is what a game does, it
takes no jobs and hands back the one it had.

To start it with the session, check the path inside `dentro-worker.service` and run:

```bash
systemctl --user link "$PWD/services/worker/dentro-worker.service"
systemctl --user enable --now dentro-worker
```

## Working by hand

```bash
./dentro build ~/Videos/kitchen.mp4      # a video or a folder of photos
./dentro serve kitchen --phone           # on the phone plugged in by USB, with debugging on
./dentro measure                         # frame rate of every variant on that phone
./dentro report                          # writes docs/measurements/phase-0.md
```

A scene takes four steps: `frames`, `cameras`, `train` and `publish`. If it stops, the same command goes on from the step
it was on. `--until cameras` tells whether a recording is good without using the graphics card.

Footage by somebody else needs a licence that allows public use, and usually a credit on the page. `--credit TEXT LINK`
adds one; repeat it for the author and the licence. See `docs/demo-scenes.md`.

Everything it makes lives in `~/.local/share/dentro`, outside the repo. Set `DENTRO_DATA` to move it.

## Checks

```bash
services/worker/tests/run.sh
BROWSER=chromium services/worker/tests/run.sh    # also uses the page like a visitor
```

They need no graphics card and no real footage. A synthetic room with a known path checks the solver against the truth.
`DENTRO_TRAINER=points` stands in for training: it paints the points COLMAP found, so every other step runs for real.
