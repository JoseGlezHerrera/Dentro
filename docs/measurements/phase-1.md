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

## What containers cost

3,000 training steps on the garden with the RX 6900 XT, in seconds: 34.5 outside, 34.8 inside with 20 processors and
35.4 with 12.
