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

A desktop draws sooner than a phone. The A35 on a real 4G is still to be measured.

After a quiet while, the function and the database are asleep and the first visit wakes them up. One visit of each kind,
on the same 4G:

| | The API answers | Cover | Name of the place | Inside |
| --- | --- | --- | --- | --- |
| First after seven quiet minutes | 3.8 s | 0.9 s | 4.7 s | **8.3 s** |
| Right after it | 0.2 s | 0.5 s | 0.7 s | 4.8 s |

The whole journey through it takes 58 s with the synthetic video, from the form to a deleted place: `e2e/published.sh`.

## What containers cost

3,000 training steps on the garden with the RX 6900 XT, in seconds: 34.5 outside, 34.8 inside with 20 processors and
35.4 with 12.
