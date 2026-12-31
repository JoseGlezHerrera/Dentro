# 8. Enter with a light version

Date: 2026-12-31. Status: accepted, and published that day.

## Context

On a real 4G, two of five first visits took longer than the goal of 8 s to get in, and one took 13 s. Nearly all of it
was the place downloading: 3.3 MB for the 250,000 splats that a phone draws. See `docs/measurements/phase-1.md`.

## Decision

**Every place has one more version, of 80,000 splats, and everybody enters with it.** It leaves out how the shine
changes with the point of view, which brings it from 1.6 MB down to 1.0 MB. The version of 250,000 downloads right
after, and takes its place without stopping the tour. Computers that keep up then get the one of a million, as before.

At the size of a phone the light version looks a little softer, and nothing is missing.

## Consequences

- On the A35 with its own SIM, half an hour apart, the wait went from 7.9 to 3.9 s, and the worst of five visits from
  13.1 to 4.5 s. All of them meet the goal.
- The good version comes 1.5 to 2.7 s later than it used to, on the same imitated network.
- A visit downloads 1 MB more, and each place takes 1 MB more of the storage.
- The page goes first: the one published before stays with the first version it gets on a phone. A worker with this
  change must not send places to a site without it.
