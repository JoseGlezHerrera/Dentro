# 9. Record with CameraX, and guide by where the phone points

Date: 2026-12-31. Status: accepted, and changed in part by [decision 12](0012-know-where-the-phone-has-been.md): where
ARCore is available, it opens the camera.

## Context

Half of the bad results so far came from the recording: sudden turns, blurred frames and bare walls close up. The app
has to control the camera and say what is wrong while there is still time. Android offers two ways of doing it.

| | CameraX 1.7.0 | ARCore 1.58.0 |
| --- | --- | --- |
| The video | The size and the quality we ask for | A data set for its own use. A good video means sharing the camera with it through Camera2, by hand |
| Exposure, focus and white balance | Ours to lock | Its own, unless the camera is shared |
| Where the phone is | It does not know. The gyroscope tells where it points | It knows, and how far things are |
| "This side is missing" | By direction | By place, which is better |
| Phones | Nearly every one since Android 8 | The ones Google has certified, with Google Play Services for AR |
| Licence | Apache 2.0 | Google's own terms: the app has to announce it, and link to Google's terms and privacy policy |

What the A35 says about its camera: exposure time, amplification and focus distance cannot be set by an app. Exposure
and white balance can be locked, and the frame rate can be fixed. It tells how much it amplifies the light, and not how
long it exposes. ARCore would not change any of that.

## Decision

**CameraX records, and the gyroscope and the frames guide.** The positions that ARCore gives would not save the slow
part: they are not precise enough to rebuild a place, and COLMAP works them out from the pictures anyway.

- 1080p and a steady 30 frames per second, in HEVC at 10 Mbit/s, or H.264 at 20 on phones without a chip for the first.
  The scenes come out the same as from 4K at 48, with a fifth of the size: see [the measurements](../measurements/phase-2.md).
- The exposure is locked once it settles, and only moves again if the picture is about to be lost. The colour of the
  light is locked for the whole recording. Focus stays automatic: it does not need to move from 1.8 m on.
- There is no microphone and no location. The app does not even ask for those permissions.
- It says one thing at a time, in large type, and the phone vibrates: people look at the place and not at the screen.

What it says, and where the numbers come from:

| It says | When | Why there |
| --- | --- | --- |
| More slowly | Over 30° per second indoors, up to 60° in the sun | In recordings from the A35, frames were 1.2 times blurrier between 20 and 30° per second indoors, and 1.3 times between 30 and 40. Outdoors nothing changed up to 60 |
| Too dark | Brightness under 45 of 255, or ISO 1600 | The good indoor recordings were between 65 and 172 |
| Only wall can be seen | Under 20 % of the picture has edges | Of 540 frames, the solver placed 4 of 20 below that, and more than 8 of every 10 above 30 % |
| Point a little lower, or higher | More than 2.5 seconds away from what the lap asks for: 25° down, or 15° up | The first recording of a whole yard spent the three laps at 20° down, and was told that everything was done. Now a lap only counts while the phone points its way |
| This side is missing | 60 % of the lap is there, and six seconds go by without anything new | Three laps: ahead, down and up. The first good recording of a living room looked 42° down, and lost its beams |

## Consequences

- A place is "seen" when the phone has pointed that way, and not when it has been there. Turning on the spot fills the
  ring as well as walking does, and that is a bad recording. The app asks people to walk, and cannot check it. The
  worker does: it refuses the video and says why, instead of publishing a place that makes no sense. See
  [the measurements](../measurements/phase-2.md).
- Everything that decides is plain Kotlin, tested without a phone or a camera.

## Not compared on the phone

The brief asked for both to be tried on the A35. That was dropped: even trying ARCore means accepting Google's terms for
it, and what it would add, the positions, is not what makes a place come out well or badly. If people turn out to need
"this side is missing" by place and not by direction, this is the decision to come back to.
