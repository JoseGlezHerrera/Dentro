# Working on Dentro

What each folder holds, how to run it all on one computer, and how it is checked. What the app is for is in the
[README](../README.en.md).

| Folder | |
| --- | --- |
| `apps/mobile` | The app: send a video, follow it, share the place. Vue, on the web and inside Capacitor for Android |
| `plugins/capture` | The camera of the Android app, which says how to record. Kotlin and CameraX |
| `apps/viewer` | The page that opens a place. Three.js and Spark |
| `services/api` | Places, queue and links. FastAPI and PostgreSQL |
| `services/worker` | From video to scene, on a computer with a graphics card. Python and containers |
| `e2e` | The whole journey, in a real browser and on a pretend phone |
| `docs` | [Decisions](adr), [threat model](threat-model.md), [measurements](measurements) and [demo scenes](demo-scenes.md) |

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
