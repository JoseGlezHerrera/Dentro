# Phase 1 results

## How long a visitor waits

A shared link opened on a Galaxy A35 (SM-A356B) in Samsung Internet, on 2026-12-31. The place is the public garden, a
file of 3.4 MB. Median of three first visits, with nothing saved from before.

| Network | Cover | Name of the place | Inside |
| --- | --- | --- | --- |
| Goal, 4G | 3 s | | 8 s |
| 4G, 9 Mbit/s and 170 ms | 0.5 s | 0.7 s | **5.9 s** |
| LTE, 12 Mbit/s and 70 ms | 0.3 s | 0.4 s | 4.4 s |
| USB cable, no limits | 0.2 s | 0.2 s | 0.8 s |

The phone is real and the network is not: the browser slows itself down. It leaves out opening an encrypted connection
with two servers, which on that 4G may add about a second. `node e2e/phone.ts LINK` repeats it, and has to be run again
once it is deployed.

What travels in a first visit is 4.5 MB: the place, 1.1 MB of code that draws it and 14 kB of everything else. The code
and the place download at the same time, so the cover does not wait for either.

## Through the published site

The public living room in Berlin, a file of 3.3 MB, opened on 2026-12-31 from the link that anybody would get. The
servers and their encrypted connections are real. The browser is on the desktop and slows its network down. Two first
visits on each, with everything awake.

| Network | Cover | Name of the place | Inside |
| --- | --- | --- | --- |
| 4G, 9 Mbit/s and 170 ms | 0.5 and 0.7 s | 0.7 and 0.9 s | **4.7 and 5.0 s** |
| LTE, 12 Mbit/s and 70 ms | 0.3 s | 0.4 and 0.5 s | 3.5 s |
| No limits | 0.2 s | 0.3 and 0.4 s | 0.9 and 1.1 s |

A desktop draws sooner than a phone, and a network that the browser imitates is always the same. The Galaxy A35 through
its own SIM, at 19:20 on New Year's Eve, five first visits that open every connection again
(`node e2e/phone.ts LINK 5 mobile`):

| | Best | Median | Worst |
| --- | --- | --- | --- |
| Cover | 0.6 s | 0.8 s | 0.9 s |
| Name of the place | 1.2 s | 1.5 s | 2.1 s |
| Inside | 4.1 s | **7.9 s** | 13.1 s |

Two of the five missed the goal of 8 s. Nearly all of the wait was the place itself: its 3.3 MB took from 2.3 to 10.5 s.

Once inside, the tour ran at 47 frames per second, looking around with a finger at 54 and walking at 59. The slowest 5%
of the frames came at 29, 29 and 47.

After a quiet while, the function and the database are asleep and the first visit wakes them up. One visit of each kind,
on the same 4G:

| | The API answers | Cover | Name of the place | Inside |
| --- | --- | --- | --- | --- |
| First after seven quiet minutes | 3.8 s | 0.9 s | 4.7 s | **8.3 s** |
| The same, once visits stopped needing the database (decision 7) | 1.1 s | 0.6 s | 1.7 s | **5.2 s** |
| Right after it, both times | 0.2 s | 0.5 s | 0.7 s | 4.8 s |

The whole journey through it takes 58 s with the synthetic video, from the form to a deleted place: `e2e/published.sh`.

## Entering with a light version

The same living room on the A35, served from this computer, with the network slowed down by the browser. Two first
visits on each. The light version has 80,000 splats without changing shine, and takes 1.0 MB.

| Network | Inside, as it was | Inside, light first | The good version, light first |
| --- | --- | --- | --- |
| 4 Mbit/s and 100 ms, like the real one above | 9.9 s | **5.3 s** | 12.6 s |
| 4G, 9 Mbit/s and 170 ms | 6.0 s | **3.0 s** | 7.5 s |

The phone draws the light version at 60 frames per second. While the good one replaced it, the longest frame took 50 ms.

Once published, five more first visits through the phone's own SIM, at 19:46 on the same evening:

| | Best | Median | Worst |
| --- | --- | --- | --- |
| Cover | 0.5 s | 0.6 s | 0.8 s |
| Name of the place | 1.0 s | 1.1 s | 1.2 s |
| Inside | 2.8 s | **3.9 s** | 4.5 s |
| The good version | 6.5 s | 8.2 s | 14.3 s |

## A real video through the published site

The public garden, 123 of its photographs turned into a video of 183 MB, on the RX 6900 XT. It was paused one minute
into the training, to see what happens. The job was handed back in 3 s, and when it went on it kept the frames and the
cameras. From there it took 11.0 minutes until the place was ready. The storage kept the place and nothing of the video.

## What containers cost

3,000 training steps on the garden with the RX 6900 XT, in seconds: 34.5 outside, 34.8 inside with 20 processors and
35.4 with 12.
