# Working on Dentro

What each folder holds, how it is built, how to run it all on one computer, and how it is checked. What the app is for
is in the [README](../README.en.md).

| Folder | |
| --- | --- |
| `apps/mobile` | The app: send a video, follow it, share the place. Vue, on the web and inside Capacitor for Android |
| `plugins/capture` | The camera of the Android app, which says how to record. Kotlin, ARCore and CameraX |
| `apps/viewer` | The page that opens a place. Three.js and Spark |
| `services/api` | Places, queue and links. FastAPI and PostgreSQL |
| `services/worker` | From video to scene, on a computer with a graphics card. Python and containers |
| `e2e` | The whole journey, in a real browser and on a pretend phone |
| `docs` | [Decisions](adr), [threat model](threat-model.md), [measurements](measurements) and [demo scenes](demo-scenes.md) |

## How it is built

From a two-minute video to a Gaussian splatting scene that a mid-range phone moves with ease, without paying for servers with a graphics card and without opening a single port at home.

```mermaid
flowchart LR
    app["<b>Android app</b><br/>Vue · Kotlin · ARCore"]
    worker["<b>Computer with a graphics card</b><br/>Python · Podman<br/>ffmpeg · COLMAP · Brush"]
    subgraph eu["Cloud, in the European Union"]
        api["<b>API and queue</b><br/>FastAPI · PostgreSQL"]
        store[("<b>Storage</b><br/>videos and places")]
    end
    viewer["<b>Viewer</b><br/>Three.js · Spark"]
    app -->|creates the place| api
    app -->|uploads the video in parts| store
    worker -->|any work?| api
    worker <-->|takes the video, leaves the place| store
    api -->|link| viewer
    store -->|3D place| viewer
```

- **The computer that does the work is also a gaming PC.** It asks the API for jobs, never the other way round. If a game is open, it waits; if it is told to stop, it hands the job back in 3 seconds. [Decision 3](adr/0003-queue-in-postgresql.md)
- **A queue without Redis or Celery.** PostgreSQL with `FOR UPDATE SKIP LOCKED`, leases with a heartbeat, and steps that can be repeated: if something falls over half way, the job goes on from where it was. [Decision 3](adr/0003-queue-in-postgresql.md)
- **Every video is a hostile file.** It is only opened in rootless containers with no network, and with limits on processor, memory and time. [Decision 4](adr/0004-uploads-are-hostile.md)
- **Links instead of accounts.** Keys travel behind the `#`, and the database only holds their digests: a stolen copy opens nothing. [Decision 5](adr/0005-links-instead-of-accounts.md)
- **Get in first, improve later.** A 1 MB version opens the door, and the good one takes its place without stopping the tour. [Decision 8](adr/0008-enter-with-a-light-version.md)
- **A tour that only shows what came out well.** The worker knows which corners were hardly recorded, and the tour cuts past them instead of showing smears. An AI that repairs pictures was tried first, and the figures said no. [Decision 14](adr/0014-show-what-came-out-well.md)
- **It can tell when somebody records by turning on the spot.** It is the most natural way to record a room, and the one that comes out worst. The pictures give it away, before it costs a quarter of an hour of graphics card. [Measurements](measurements/phase-2.md#turning-on-the-spot)
- **Tests that walk.** A pretend phone goes round a virtual room, loses its network and its app half way through the upload, and there still has to be a place to walk into at the end. [How it is tested](#checks)

The [fourteen design decisions](adr) tell which options were turned down, and why.

## Try it on one computer

It takes Linux, Podman, Node 24 or later, [uv](https://docs.astral.sh/uv/) and a graphics card with Vulkan.

```bash
services/worker/setup.sh      # once: builds the containers, about 7 minutes
./local.sh                    # prints the address to open
./local.sh --phone            # also opens it on an Android phone plugged in by USB
```

Nothing outside the computer can connect to it. [Publishing it](deploy.md) takes three free accounts.

## The Android app

```bash
apps/mobile/setup.sh                      # once: a JDK and Google's SDK, inside your account
apps/mobile/android.sh --install          # builds it and puts it on the phone plugged in by USB
apps/mobile/android.sh --install --local  # the same, working with ./local.sh instead of with the published service
```

It works from Android 8 on. It asks for the camera and for permission to notify, and for nothing else.

## Checks

```bash
apps/build.sh && npm test --prefix apps/mobile && npm test --prefix apps/viewer
apps/mobile/android.sh --test
services/api/test.sh
services/worker/tests/run.sh
BROWSER=chromium e2e/run.sh
e2e/app.sh                                # after `apps/mobile/setup.sh --emulator`
```

None of them needs a real phone or real footage, and CI runs all but the last. That one walks a pretend phone round a
virtual room, cuts its line, kills the app halfway through the upload, and still expects a place at the end.

## Pictures in the README

They show the two [demo scenes](demo-scenes.md) and a virtual room, never anybody's home. `docs/assets/social.jpg` is the
one for links to this repository: it goes in by hand, in the repository's settings.
