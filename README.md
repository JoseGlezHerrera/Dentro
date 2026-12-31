# Dentro

Record a place that matters to you and walk back into it. A video from a phone becomes a 3D space, and a link opens it in
any browser, with nothing to install.

Work in progress. A video already becomes a link. The Android app with guided recording comes next, and then voice notes
left in the place where they belong.

| Folder | |
| --- | --- |
| `apps/mobile` | The app: send a video, follow it, share the place. Vue |
| `apps/viewer` | The page that opens a place. Three.js and Spark |
| `services/api` | Places, queue and links. FastAPI and PostgreSQL |
| `services/worker` | From video to scene, on a computer with a graphics card. Python and containers |
| `e2e` | The whole journey in a real browser |
| `docs` | Decisions, threat model and measurements |

## Try it on one computer

It takes Linux, Podman, Node 22.18 or later, [uv](https://docs.astral.sh/uv/) and a graphics card with Vulkan.

```bash
services/worker/setup.sh      # once: builds the containers, about 7 minutes
./local.sh                    # prints the address to open
./local.sh --phone            # also opens it on an Android phone plugged in by USB
```

Nothing outside the computer can connect to it. [Publishing it](docs/deploy.md) takes three free accounts.

## Checks

```bash
apps/build.sh && npm test --prefix apps/mobile && npm test --prefix apps/viewer
services/api/test.sh
services/worker/tests/run.sh
BROWSER=chromium e2e/run.sh
```

None of them needs a graphics card or real footage, and CI runs all four.
