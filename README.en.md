<p align="right"><a href="README.md">Español</a> · <b>English</b></p>

<p align="center">
  <a href="https://pasen-dentro.vercel.app/e/#IRdlcNSDyX6gxGYnnA3lDQ">
    <picture>
      <source media="(prefers-reduced-motion: reduce)" srcset="docs/assets/cover-still.webp" />
      <img src="docs/assets/cover.webp" width="100%" alt="Dentro. A door opens in a dark wall, and behind it there is a living room with two guitars, plants and tall windows. The picture goes through the door and walks around." />
    </picture>
  </a>
</p>

<h1 align="center">Some places are worth going back to</h1>

<p align="center">
  <b>Record a place with your phone, and step back into it whenever you like.<br />
  Whoever gets the link walks in from their browser: nothing to install, no sign-up.</b>
</p>

<p align="center">
  <a href="https://github.com/JoseGlezHerrera/Dentro/actions/workflows/ci.yml"><img src="https://github.com/JoseGlezHerrera/Dentro/actions/workflows/ci.yml/badge.svg?branch=main" alt="CI" /></a>
  <!-- TODO(Play): once the app is published, put the official "Get it on Google Play" badge here, linked to its page -->
</p>

<p align="center">
  Private beta &nbsp;·&nbsp; Coming&nbsp;to&nbsp;Google&nbsp;Play &nbsp;·&nbsp;
  <a href="#ask-for-an-invite"><b>Ask for an invite</b></a> &nbsp;·&nbsp;
  <a href="https://pasen-dentro.vercel.app/privacidad">Privacy</a>
</p>

*Dentro* is Spanish for *inside*.

## Come in, it is open

You can visit these two places right now, on a phone or on a computer.

<p align="center">
  <a href="https://pasen-dentro.vercel.app/e/#IRdlcNSDyX6gxGYnnA3lDQ"><img src="docs/assets/berlin-en.webp" width="49%" alt="Step into a living room in Berlin" /></a>
  <a href="https://pasen-dentro.vercel.app/e/#7YeRsdRj7_LPIBWJyNd7Vg"><img src="docs/assets/garden-en.webp" width="49%" alt="Step into a garden" /></a>
</p>

<p align="center"><sub>These demos come from camera photos by other authors, not from the app. <a href="#credits">Credits</a></sub></p>

## What is Dentro?

Your grandmother's kitchen. Your first flat. The workshop that closes this month. Photos show what they looked like. **Dentro lets you be there again.**

You record the place while walking, as you would any video, and it becomes a 3D space you can move around in: go up to the table, turn round, look out of the window. Then you send a link to whoever you like, and they walk in too.

It is for your grandparents' house before it is sold, for the flat you are moving out of, for the shop that is closing down, and for anyone far away who would like to be home for a while.

## How it works

<p align="center">
  <img src="docs/assets/phones-en.webp" width="100%" alt="Three phones. On the first one, the app is recording a kitchen and says “Slower”. On the second one, the page of “Grandma's kitchen” lets you create a link and choose how long it lasts. On the third one, the browser shows a living room in 3D with a button to walk." />
</p>

1. **Record.** A couple of minutes walking around the place. The app guides you as you go (“Slower”, “Too dark: turn the lights on”, “This side is missing”) and tells you when you have everything.
2. **Share.** The video uploads by itself, even with the app closed, and your phone tells you when the place is ready: about a quarter of an hour. Then you create a link that lasts a day, a week, a month or for ever.
3. **Step in.** One button to walk, a finger to look around, and an automatic tour for anyone who would rather not touch a thing.

<sub>Screens of the app with sample data. The kitchen is a virtual room, and the living room is one of the demos.</sub>

## Why Dentro

- **For anyone.** It is designed so that a 70-year-old can find their way around in five seconds.
- **It asks nothing of the person who gets the link.** No app and no account: on a mid-range phone with 4G, they are inside in about 4 seconds.
- **Made for remembering, not for measuring.** It does not compete with apps that scan objects or buildings. It is about the places that matter, and the people you share them with.
- **No broken results.** If a recording is not good enough, it explains what happened and how to do it again.

## Next: the voices

This is the piece that will make sense of all the rest: **voice notes left in one exact spot**. Walk up to the table and hear your grandmother tell what happened at it. Walk away, and her voice fades. Whoever gets the link will be able to leave their own, if you let them, and there will be text for anyone who cannot hear them.

It is not built yet. It comes next.

## What happens at home stays at home

Dentro keeps the inside of people's homes. That is why it keeps as little as it can.

- **Nobody gets in without your link.** It carries a random 128-bit key, stays out of search engines, and you can close it at any time.
- **The video does not stay.** It is deleted when the processing ends, whether it went well or not. Location and other hidden data never reach the scene.
- **Deleted means deleted.** The scene, its links and every one of its files.
- **No accounts.** Nobody asks for your name or email. No advertising, cookies or statistics either.
- **Only the permissions it needs.** The camera and, if you want, notifications. No microphone, no location.
- **In the European Union.** That is where places are stored.

**And what nobody can promise.** Whoever sees a place can take a screenshot of it. And while a video is being processed it sits on the computer of Dentro's author, who could watch it. The app says so before you upload and before you share. The rest is on the [privacy page](https://pasen-dentro.vercel.app/privacidad) and, in full detail, in the [threat model](docs/threat-model.md).

## Measured, not promised

On a Samsung Galaxy A35, a mid-range phone, through the 4G of its own SIM:

| | Goal | Measured |
|---|---|---|
| From tapping the link to being inside | under 8 s | **3.9 s**, the median of five visits; the worst, 4.5 s |
| Data needed to get in | 20 MB at most | **2.1 MB**; 5.4 MB in all with the good version |
| Smoothness while walking | 30 fps | **59 fps** |
| Smoothness in the automatic tour | 30 fps | **47 fps** |
| Recording with the app | 1080p at 30 fps | **0 frames lost** out of 660 |

How it was measured, what went wrong along the way, and what is still to be measured: [visits](docs/measurements/phase-1.md) and [app](docs/measurements/phase-2.md).

## Inside Dentro

From a two-minute video to a Gaussian splatting scene that a mid-range phone moves with ease, without paying for servers with a graphics card and without opening a single port at home.

```mermaid
flowchart LR
    app["<b>Android app</b><br/>Vue · Kotlin · CameraX"]
    subgraph eu["Cloud, in the European Union"]
        api["<b>API and queue</b><br/>FastAPI · PostgreSQL"]
        store[("<b>Storage</b><br/>videos and places")]
    end
    subgraph pc["Computer with a graphics card, no open ports"]
        worker["<b>Worker</b><br/>Python · Podman"]
        gpu["ffmpeg → COLMAP → Brush"]
    end
    viewer["<b>Viewer</b><br/>Three.js · Spark"]
    app -->|creates the place| api
    app -->|uploads the video in parts| store
    worker -->|any work?| api
    store -->|video| worker
    worker <--> gpu
    worker -->|3D place| store
    api -->|link| viewer
    store -->|3D place| viewer
```

- **The computer that does the work is also a gaming PC.** It asks the API for jobs, never the other way round. If a game is open, it waits; if it is told to stop, it hands the job back in 3 seconds. [Decision 3](docs/adr/0003-queue-in-postgresql.md)
- **A queue without Redis or Celery.** PostgreSQL with `FOR UPDATE SKIP LOCKED`, leases with a heartbeat, and steps that can be repeated: if something falls over half way, the job goes on from where it was. [Decision 3](docs/adr/0003-queue-in-postgresql.md)
- **Every video is a hostile file.** It is only opened in rootless containers with no network, and with limits on processor, memory and time. [Decision 4](docs/adr/0004-uploads-are-hostile.md)
- **Links instead of accounts.** Keys travel behind the `#`, and the database only holds their digests: a stolen copy opens nothing. [Decision 5](docs/adr/0005-links-instead-of-accounts.md)
- **Get in first, improve later.** A 1 MB version opens the door, and the good one takes its place without stopping the tour. [Decision 8](docs/adr/0008-enter-with-a-light-version.md)
- **It can tell when somebody records by turning on the spot.** It is the most natural way to record a room, and the one that comes out worst. The pictures give it away, before it costs a quarter of an hour of graphics card. [Measurements](docs/measurements/phase-2.md#turning-on-the-spot)
- **Tests that walk.** A pretend phone goes round a virtual room, loses its network and its app half way through the upload, and there still has to be a place to walk into at the end. [How it is tested](docs/development.md#checks)

The [ten design decisions](docs/adr) tell which options were turned down, and why.

## Roadmap

- [x] From video to link, on the web
- [x] Android app with guided recording, being tested
- [ ] Voices left in places, including those of visitors
- [ ] Google Play
- [ ] Later on, stepping in with a VR headset

## Questions

**Do I need an expensive phone?**<br />
No. It is developed and measured on a Galaxy A35, a mid-range phone with no depth sensor. The app installs on Android 8 and later.

**Which places come out well?**<br />
Rooms with furniture and things in them, workshops, and gardens with no wind, in good light. Mirrors, glass, water, bare walls and anything that moves while you record come out badly.

**Can I go into every corner?**<br />
Into the ones you walked past while recording. Beyond them the scene falls apart, so Dentro does not let you out.

**What about an iPhone?**<br />
The app is for Android. Links open in the browser, and the website also takes a video you already have, but none of it has been tried on an iPhone yet.

**How much does it cost?**<br />
The beta is free, and by invitation.

## Ask for an invite

Each place takes up a graphics card for a quarter of an hour, so invites go out little by little. [Write here](https://jose-glez.vercel.app/#contact) and say which place you want to keep.

Would you rather wait for Google Play? Press **Watch → Custom → Releases** at the top of this page, and GitHub will tell you when it is out.

Something does not work? Open an [issue](https://github.com/JoseGlezHerrera/Dentro/issues), without pasting your links or anything from your home into it: issues are public.

## Credits

- **The two demos** are 3D adaptations of the photos “berlin”, from [Zip-NeRF](https://jonbarron.info/zipnerf/), and “garden”, from [Mip-NeRF 360](https://jonbarron.info/mipnerf360/). Their authors are Jonathan T. Barron, Ben Mildenhall, Dor Verbin, Pratul P. Srinivasan and Peter Hedman, and their licence is [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The pictures on this page come from them too.
- **Dentro stands on** [COLMAP](https://colmap.github.io/), [Brush](https://github.com/ArthurBrussee/brush), [Spark](https://sparkjs.dev/), [Three.js](https://threejs.org/), [splat-transform](https://github.com/playcanvas/splat-transform), [FFmpeg](https://ffmpeg.org/), [Vue](https://vuejs.org/), [Capacitor](https://capacitorjs.com/) and [FastAPI](https://fastapi.tiangolo.com/). Thank you.

## Licence and legal notice

© 2026-2027 José Carlos González Herrera. This repository does not include a licence file.

---

<p align="center">Made in the Canary Islands by <a href="https://jose-glez.vercel.app">José Carlos González Herrera</a></p>
<p align="center"><sub>Want to see how it is built? → <a href="docs/development.md">docs/development.md</a></sub></p>
