# Phase 2 results

Measured on 2026-12-31 on the desktop or on a pretend phone, except for the first recordings of the app on a Galaxy A35,
which are from the night after. The last section says what is still to be measured on it.

## How the phone should record

The same living room, 95 seconds recorded in 4K by the phone's own camera app, turned into what the app would record.
The same frames, the same camera positions and 12,000 training steps for all of them. Each scene is compared with
pictures of the original video that the training did not see.

| Recording | Size | Likeness to the original |
| --- | --- | --- |
| 4K, H.264 at 48 Mbit/s, as recorded | 573 MB | 28.68 and 28.70 dB, in two runs |
| 1080p, H.264 at 20 Mbit/s | 236 MB | 28.84 dB |
| **1080p, HEVC at 10 Mbit/s** | **124 MB** | **28.81 dB** |
| 1080p, H.264 at 10 Mbit/s | 118 MB | 28.50 dB |

4K adds nothing: the pipeline works with frames of 1920 pixels. The app records HEVC at 10 Mbit/s when the phone has a
chip for it, and H.264 at 20 when it does not. Two minutes take about 160 MB instead of 720, so sending them on a line
that uploads 5 Mbit/s takes four minutes instead of nineteen.

The encoder of this test was the desktop's, and the pictures came from a larger recording. The phone's own may do worse.

## Turning on the spot

The most natural way of recording a room is to stand in the middle and turn round, and it is the worst one: from a single
place there is no telling how far away anything is. The ring of the app fills up all the same, and the first version of
the pipeline published the result. It had placed 72 % of the frames, spread over seven kilometres.

The first rule against it looked at the result: the angle between the views of each point, with a limit of 3°. **It let
some through by chance.** When the positions mean nothing, so does what is measured on them: of six pieces of 13 seconds
of a recording that never left the spot, two gave more than 3°, and the journey of the app published another.

Now the pictures are asked, before there are any positions. To somebody who turns, everything turns at once. To somebody
who walks, what is near moves more than what is far. So the turn between each two pictures is undone, and what is left
is measured in thousandths of the long side of the picture. The answer is what a quarter of the pictures exceed with
three others, so that a wrong match decides nothing. The lens is not known, because phones crop the picture to steady it:
several are tried, and what counts is whether turning explains everything with any of them. It takes a few seconds.

| 29 recordings | Left after turning |
| --- | --- |
| Seven that never left the spot, one of them also in six pieces of 13 seconds | 0.9 to 2.1 ‰ |
| **Limit: under this it is refused, and it says why** | **5 ‰** |
| A virtual room, walking 1.2 m from its middle, three times | 15 to 18 ‰ |
| Seven of real places, in video and in photos | 37 to 83 ‰ |

A real phone is no noisier than the pretend one. In the corners of the living room the Galaxy A35 turned up to 45° moving
less than 5 cm, and nine out of ten of those pairs of pictures were under 3.4 ‰.

**The middle of the lens is not known either.** When the app began to ask the camera for 16:9 (see below), `e2e/app.sh`
published a recording made on the spot. Everything fits if the pretend phone cuts that picture from one edge of a 4:3
one, instead of from its middle, and then turning no longer looks like turning. Android asks for the middle, so real
phones should not do it, but nothing was checking. Now three places are tried for the middle of the lens: where it
should be, and where a cut from either edge leaves it.

| | Before | Now |
| --- | --- | --- |
| Four recordings that never left the spot | 5.9 to 6.8 ‰, not noticed | **1.0 to 1.3 ‰, refused** |
| The same with the app as it was, one recording | 1.0 ‰ | |
| A virtual room, 40 cm from its middle, right on the limit | 9.7 ‰ | 5.0 ‰ |
| A virtual room, walking 1.2 m from its middle | 15.7 ‰ | 14.6 ‰ |
| Seven of real places | 37.1 to 83.2 ‰ | 36.9 to 83.2 ‰ |

In between is who turns holding the phone away from the body. The path that a pretend phone really followed is known, so
the positions that the solver found can be checked. It made the same three laps of a virtual room, 55 seconds each:

| Distance from the middle | Left after turning | Frames placed | Typical error in the position | Now |
| --- | --- | --- | --- | --- |
| None: the hand turns | 1.6 ‰ | 72 % | Nonsense | Refused, and it says why |
| 20 cm, phone close to the body | 2.5 ‰ | 67 % | 7 cm | Refused, and it says why |
| 40 cm, arms stretched | 4.1 ‰ | 63 % | 8 cm | Refused, and it says why |
| 1.2 m, walking | 17 ‰ | 79 % | 6 cm | Accepted |

That room has large bare walls, which is why so many frames are lost in it. In a synthetic one with something to recognise
everywhere, every frame is placed at any distance. Up to 20 cm (3.3 ‰) it is refused. 35 cm (5.9 ‰) are accepted, and
they do give a sound place, although a small one: there is no walking further than the phone went.

The app could notice it while they record, by comparing how much the picture moves with how much the gyroscope says it
turned. That is only worth doing if people turn out to need it.

The size that the solver estimates was right within 5 %: a circle of 1.20 m came out as 1.25, and one of 0.40 as 0.42.

## Frames placed at random

Solving the same walk round a virtual room ten times, leaving out other frames each time, and then with six different
seeds each, put frames where nobody had been: **in 19 of the 60 solutions some frame was more than 10 metres away** from
a room of 4 metres, and in the worst one it was 4.7 kilometres away. The tour visits every frame, so it would have taken
people there.

Those frames saw 0 to 5 of the points that the rest see, and with that few any position will do. The incremental mapper
of COLMAP asks for 30 before it places a frame. The global one asks for nothing. Now a frame that sees fewer than 15
counts as not placed.

| Recording | Frames taken out | The furthest one, before and after |
| --- | --- | --- |
| The virtual room, 60 solutions | 7 to 14 of about 115 | 4.7 km and 2.3 m |
| The living room, 95 seconds | 5 of 283 | 5.2 m and 5.1 m |
| The car, the garden, Berlin and South Building | None | The same |

## Sending with the app closed

On a pretend phone with Android 17 and a line of 40 Mbit/s, which `e2e/app.sh` repeats in three minutes:

| What happens | What the app does |
| --- | --- |
| The line goes and Android stops the app, both at half way | It starts again by itself and ends. The parts that had arrived are not sent again |
| The phone is restarted half way | It goes on after starting, without opening the app |
| The person leaves the app | It goes on, with a notification that shows how far it is |
| The place is ready, or it is not | The phone says so, and the recording is deleted or given back |

The app takes 1.6 MB as it would be handed out. The web pages grew from 47 to 51 kB, compressed.

## The app on a Galaxy A35

Recordings of 18 to 35 seconds, indoors with lamps on, in the small hours of 2027-01-01 (SM-A356B, Android 17). None was sent.

**The first one came out in 720p.** This phone cannot give three streams of pictures at once, so CameraX shares one of
them between the screen and the video. The screen asked for 4:3 and the video for 16:9, the shared stream became
1440×1080, and the video cut out of it was smaller than what had been asked for. Now both ask for 16:9.

| | Before | After |
| --- | --- | --- |
| Video | HEVC, 720×1280 | **HEVC, 1080×1920 at 30 fps and 10 Mbit/s** |
| Frames lost | 0 of 836 | **0 of 660**, and none took longer than 33.4 ms |
| The worker's first step | | Accepts it in 6 s, and keeps its brightness |

- **The laps went on in the dark.** Time waiting for a side to appear counted as patience, and would have ended in "That
  is everything" with nothing seen. Time in the dark, moving too fast or with the phone lying down no longer counts.
- **The exposure stays locked**, but under lamps it let go five times in 11 s. With wider limits it let go twice in 18 s,
  while panning from a lamp to a dark corner.
- The image appears 2.2 to 2.8 s after allowing the camera. After the four recordings the battery had gone from 25.2 to
  27.9 °C.

## The first whole recording with the app

A yard with a shed, by day, on 2027-01-01: 135 s in one take, sent over wifi. Nobody explained anything beforehand.

| | |
| --- | --- |
| Video | 168 MB |
| From the queue to a place that can be opened | 17.6 min: 1 choosing pictures, 8 finding the cameras, 7.5 training, 1 publishing |
| Pictures placed | **389 of 400** |
| Movement besides turning | 65 thousandths of the picture; below 5 it is refused |
| Battery temperature | from 23.9 to 26.6 °C |

It can be recognised and walked through, and what was close is sharp. Further away there is a dark haze. What the
guide's own log says about it:

- **The three laps were the same lap.** The phone pointed 15° down in the first, 20° in the second and 22° in the third,
  the one that asks for a little *up*. It had asked to "look" up, which can be done with the eyes; now it says "point".
- **"That is everything" was not true.** The third lap ended after 25 s without seeing anything new, with nothing
  recorded upwards. Now a lap only counts while the phone points its way, and the app no longer says that it is
  everything: it knows where the phone has pointed, and not where the person has been.
- **The exposure let go six times**, going from the dark shed to the white walls and back.
- **The notice never came.** The phone had not been allowed to notify, and the app promised it all the same. Now it
  only promises it when it can.

## The same light in every picture

The same recording of a living room, trained twice for 30,000 steps: as it was, and after
[evening out its light](../adr/0011-the-same-light-in-every-picture.md). Its pictures differ by 1.95 stops. One of every
ten was kept out of training, and both are compared with the real picture *in its own light*. Brush's own figures, 29.5
and 32.9 dB, cannot be compared with each other: each one is judged against different pictures.

| 29 pictures that training never saw | As it was | Evened out |
| --- | --- | --- |
| Closeness to the real picture | 29.76 dB | **30.92 dB** |
| The same, after giving the first one the best brightness for each picture | 30.28 dB | **30.92 dB** |
| Pictures in which it is closer, against that second figure | 8 | **21** |
| Splats | 1,134,842 | **779,467** |
| Training | 8.1 min | **6.6 min** |
| The new step | | 38 s, on the processor |

The dark stains on the walls and the floor are gone. Where it is worse, it is by 2.2 dB at most. This room had an even light to begin
with: a yard with a dark shed, which is what this is for, has not been tried yet.

## Sharper places

A recording of 4:33 of a yard with two covered areas, made with the app on the Galaxy A35. 36 of its pictures were kept out of
training. "Detail" is how much of what the real picture has, fine, medium and coarse, is in the result and in its place.

**The map.** The same training with the map as it was and after [refining it](../adr/0013-describe-the-lens-in-full.md):

| | As it was | Refined |
| --- | --- | --- |
| Distance of a typical point from where it should be | 0.70 px | **0.35 px** |
| Pictures in their place, of 400 | 351, and 25 more out of place | **362** |
| Closeness | 26.85 dB | **28.04 dB** |
| Detail | 26, 47 and 72 % | **43, 65 and 83 %** |
| The new step | | 100 s, on the processor |

**The same video gives a different map each time.** The first time that the published service made this yard, five pictures were up
to 27 metres away. Another three runs of the mapper, and what is left of each after taking out the leaps and refining it:

| Run | Placed by the mapper | Longest leap, in usual steps | Placed in the end | Longest leap |
| --- | --- | --- | --- | --- |
| 1 | 374 | 18 | 362 | 5 |
| 2 | 374 | 71 | 355 | 5 |
| 3 | 376 | 353 | 362 | 5 |

A typical point is 0.355 pixels from where it should be in all three.

Where the lens was already well described there is nothing to gain, and it has to do no harm. Each figure is a training of
12,000 steps, judged by one of every eight pictures:

| | As it was | With the whole lens, always | **Only if it explains 5 % more** |
| --- | --- | --- | --- |
| Living room, by the phone's own app, which straightens its videos | 30.30 and 30.18 dB | 30.56 dB | 30.35 dB |
| Garden, from a good camera | 27.06 and 27.08 dB | 26.84 and 26.77 dB | 27.06 dB |

**The whole job**, for those 4:33 of video: 24 minutes. Choosing pictures 1.4, placing them 9.4, training 7.0, and the three
versions for the page 6.0, which used to take less than one.

**What did not help.** Each one against the 28.04 dB and 43, 65 and 83 % of above:

| | Closeness | Detail | Training |
| --- | --- | --- | --- |
| 3,000,000 splats instead of 1,500,000 | 28.37 dB | 45, 68 and 84 % | 14 min instead of 9 |
| The same, once trimmed for the page | no difference | no difference | |
| Brush's `mip` way of drawing | 28.20 dB | 43, 65 and 83 % | the same |
| Twice the weight for structure | 28.02 dB | 44, 67 and 84 % | the same |
| 821 pictures instead of 400, against 28.53 dB on the 28 pictures both can be judged by | 27.48 dB | 39, 62 and 82 % | 38 min, sharing the card |
| A loss that imitates the eye (`lpips`) | | | stopped: it would have taken hours |

**From the trained scene to the page.** Drawn by Brush, at full size:

| | Closeness | Detail |
| --- | --- | --- |
| 250,000 splats, trimmed and trained 8,000 steps more | 27.38 dB | 32, 53 and 76 % |
| 350,000, the same | 27.50 dB | 35, 56 and 77 % |
| 350,000, with 15,000 steps | **27.72 dB** | **36, 57 and 79 %** |
| 350,000, trained with that limit from the start | 27.24 dB | 33, 52 and 74 % |
| 1,000,000, trimmed and trained 8,000 steps more | **28.01 dB** | **41, 63 and 81 %** |
| 1,000,000, trained with that limit from the start | 27.97 dB | 40, 62 and 81 % |

What a visitor gets, before and after everything, is in [decision 2](../adr/0002-drawing-on-a-phone.md).

## Knowing where the phone has been

On the Galaxy A35, with ARCore 1.58.0, in a yard with two covered areas.

| | |
| --- | --- |
| A walk of 2:34 | It never got lost. At most 0.57 m/s, and it saw the change from one area to the other |
| Its video | 4,590 frames at 1080p, one gap after the first second |
| What the solver made of it | 356 of 400 pictures placed. It got lost in fast turns and close to a bare wall |
| Time for each picture, both cameras taking turns in front of the same thing | 30 ms with ARCore and 30 ms with CameraX |

How much detail a turn costs at 30 ms, in the same video. It compares the edges that a turn blurs with the ones it does
not, in the picture and in a copy eight times smaller:

| Degrees per second | Pictures | Detail left |
| --- | --- | --- |
| 0 to 5 | 112 | 0.91 |
| 5 to 10 | 75 | 0.86 |
| 10 to 15 | 45 | 0.78 |
| 15 to 25 | 44 | 0.67 |
| 25 to 40 | 40 | 0.65 |

In a second walk, of 4:33, it kept sending the person to where they had already been. Of the 15 squares of the map that
were not done at the end, 12 had been seen from close, but always from the same point. They are now told apart. With that
walk played back, in its last 54 seconds the app would have asked for something during 14, always within 2.5 m, and it
would have said that it was over during the other 40. In the real one it never got to say it.

## A tour that looks like a video

The same yard, drawn without the page. "Likeness" is LPIPS, a distance that imitates the eye: lower is better.

**From where it was recorded, it looks almost like the recording.** For the second row, eight groups of five pictures in a row were
kept out of training, which is harder than leaving out one of every eight:

| 1,500,000 splats, seen from | Closeness | Likeness |
| --- | --- | --- |
| The 328 pictures it was trained with | 29.8 dB | 0.16 |
| The 40 it never saw | 24.7 dB | 0.27 |

**How many matched points a picture has says how it will come out.** In the 328 of above, next to a typical picture of the place:

| Points | Pictures | Likeness | Over 0.25 |
| --- | --- | --- | --- |
| Under 10 % | 33 | 0.28 | 45 % |
| 10 to 30 % | 22 | 0.23 | 41 % |
| 30 to 50 % | 26 | 0.19 | 12 % |
| 50 to 100 % | 74 | 0.16 | 7 % |
| More | 173 | 0.12 | none |

The same order holds in the building (a rank correlation of -0.83) and in the living room (-0.55), and only just in Berlin (-0.18).

**The tour, before and after [showing only what came out well](../adr/0014-show-what-came-out-well.md).** Views evenly spread over the
whole tour, 48 in the yard and 36 in the others, with the version for phones. "Smears" are views with hardly any detail. Detail also
grows because the floor is no longer there, so it says what people see, not that the place is better:

| | Seconds | Cuts | From the nearest picture, half under | Fine detail | Smears |
| --- | --- | --- | --- | --- | --- |
| Yard | 111 → 72 | 7 → 5 | 0.10 → 0.08 m, 4.5 → 3.0° | +25 % | 4 → 0 % |
| Living room | 54 → 22 | 0 → 1 | 0.04 → 0.04 m, 4.3 → 1.4° | +22 % | 33 → 0 % |
| Garden | 105 → 111 | 0 → 1 | 0.43 → 0.15 m, 5.5 → 3.2° | +9 % | none |
| Car | 40 → 37 | 0 → 1 | 0.19 → 0.12 m, 4.4 → 2.4° | +26 % | 3 → 0 % |
| Berlin | 125 → 163 | 0 → 2 | 0.24 → 0.20 m, 10.0 → 6.3° | +4 % | none |

Closer to the recording is also closer to the hand that held the phone. Nineteen moments out of twenty are within 2.3 cm of the
average of their second in the yard, where it was 1.5, and within 3.7 cm in the living room, where it was 1.7.

**What did not repair the place.** Each row is a training of 15,000 steps, judged by the 40 pictures it never saw. One run of each,
so a tenth of a decibel means nothing:

| | Closeness | Detail | Likeness |
| --- | --- | --- | --- |
| As it is done today | 24.56 dB | 13, 26 and 39 % | 0.284 |
| With 164 more views, drawn beside the walk and cleaned by Fixer at a strength of 50 | 24.68 dB | 13, 26 and 40 % | 0.288 |
| The same at 120 | 24.64 dB | 13, 26 and 41 % | 0.291 |
| Without the 32 most blurred pictures | 24.42 dB | 12, 25 and 38 % | 0.281 |
| Without shine | 24.29 dB | 13, 25 and 39 % | 0.291 |
| Brush's `mip` way of drawing | 24.52 dB | 12, 26 and 39 % | 0.285 |
| Three times the decay of opacity | 24.58 dB | 13, 27 and 40 % | 0.281 |
| 600,000 splats | 24.18 dB | 11, 23 and 36 % | 0.319 |

Cleaning the drawn views themselves, without training again, does not help either: 24.73 dB at 50 and 24.16 at its usual strength,
250, against 24.65. Bending of the picture while the phone turns is not the reason: it leaves under 0.05 pixels.

## The page on a Galaxy A35

The published page on 2027-01-02, in Samsung Internet, through wifi: the first seconds of the tour of the yard, with
349,823 splats, from two seconds after they are on show. The screen gives 60 frames per second at most. One run of each.

| Pixels for each one of the page | Seconds | Frames per second | Slowest 5 % |
| --- | --- | --- | --- |
| As the page chooses, between 1.5 and 2.5 | 40 | **44** | 23 |
| Always 1.5 | 40 | 55 | 29 |
| All that the screen has, 2.8 | 20 | 20 | 11 |

The last row is only for the picture drawn when the view stops: one takes about 50 ms. The phone did not report any heat.
The rest of the tour was not measured.

## Still to be measured on the Galaxy A35

- How the scene compares with one of the same place from the phone's own camera app.
- An upload on its own 4G with the screen off, and how warm the phone gets after three minutes of recording.
