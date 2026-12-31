# 8. Enter with a light version

Date: 2026-12-31. Status: proposed. Tested, not published yet.

## Context

On a real 4G, two of five first visits took longer than the goal of 8 s to get in, and one took 13 s. Nearly all of it
was the place downloading: 3.3 MB for the 250,000 splats that a phone draws. See `docs/measurements/phase-1.md`.

## Decision

**Every place has one more version, of 80,000 splats, and everybody enters with it.** It leaves out how the shine
changes with the point of view, which brings it from 1.6 MB down to 1.0 MB. The version of 250,000 downloads right
after, and takes its place without stopping the tour. Computers that keep up then get the one of a million, as before.

At the size of a phone the light version looks a little softer, and nothing is missing.

## Consequences

- On the A35 the wait goes from 6.0 to 3.0 s on a normal 4G, and from 9.9 to 5.3 s on a slow one.
- The good version comes 1.5 to 2.7 s later than it used to.
- A visit downloads 1 MB more, and each place takes 1 MB more of the storage.
- The page goes first: the one published before stays with the first version it gets on a phone. A worker with this
  change must not send places to a site without it.
