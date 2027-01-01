# 12. Know where the phone has been, with ARCore

Date: 2027-01-01. Status: accepted. It changes part of [decision 9](0009-record-with-camerax.md).

## Context

The first person to record a whole yard was told that everything was done without having been in all of it. The gyroscope
tells where a phone points, and not where it is: pointing at a shed from across the yard looked the same as going in.
That is what decision 9 left as the reason to come back to it.

## Decision

**On the phones that allow it, ARCore opens the camera and says where the phone is and how far things are. On the rest,
CameraX records as before**, and it also takes over if ARCore fails to start.

- The place is cut in cubes of 25 cm. One is done when it has been seen from closer than 3.5 m and from two points at least
  8° apart, which is what it takes to work out where it is.
- A small map shows the place from above: lit, recorded; half lit, seen from one point only; an outline, still missing.
- After the three laps, the app points at what is missing, the big and near parts first. It does not send anybody back to
  where they have already been, unless it is next to them: there, it asks for a step to one side.
- It does not insist for ever. After 15 seconds of being asked to point up, or 25 without anything new, it lets go.
- "More slowly" depends on how long the camera takes for each picture: from 20° per second with the 30 ms that a
  Galaxy A35 takes indoors and in the shade, and up to 60 in the sun.

## Consequences

- The exposure and the colour of the light cannot be locked: an app must not change the camera's requests while ARCore is
  running. The worker evens out the light afterwards, see [decision 11](0011-the-same-light-in-every-picture.md).
- The video is as good as before: 1080p, 30 frames per second, HEVC at 10 Mbit/s, and as sharp, because both cameras take
  the same time for each picture. See [the measurements](../measurements/phase-2.md).
- It needs `HIGH_SAMPLING_RATE_SENSORS`. Without it ARCore starts, gets no motion and loses the phone within seconds.
- Google's terms have to be announced where the recording starts, and explained in the privacy page. Both are there.
- Positions and distances stay in memory and go when the recording ends. Only the version for developers writes them, in
  the app's own folder and for the last recording, to try other ways of deciding what is missing.
- What decides is still plain Kotlin, tested without a phone: `Covered.kt` and `Guide.kt`.
