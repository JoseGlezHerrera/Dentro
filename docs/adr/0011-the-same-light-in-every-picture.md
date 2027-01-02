# 11. Give every picture the same light before training

Date: 2027-01-01. Status: accepted.

## Context

A phone lets in more light in a dark shed than in the yard outside. In the first whole recording with the app the exposure
moved six times, over about four stops. From the yard the shed is black, and from inside it is bright. Brush takes both
for true, has no setting for the exposure of each picture, and explains the difference with a dark haze at the door.

| | What it would take |
| --- | --- |
| Lock the exposure for the whole recording | Nothing, but either the shed or the yard is lost |
| A trainer that learns the exposure of each picture | Another trainer. Brush is the one that works on this graphics card |
| **Even out the pictures before training** | One more step, on the processor, after the cameras are placed |

## Decision

**The solver rewrites the pictures as if the camera had never changed how much light it let in.**

- The points that COLMAP matched between pictures tell how much light each one let in: the same point has to look the
  same in all of them. It is a robust least squares problem, so reflections and mistaken points count less.
- One tone curve serves the whole place, so that a point has one brightness wherever it is seen from. The more the
  pictures differ, the more it lifts the shadows, so that the sun and the shed fit together.
- What is burnt or black in one picture, and not in another that let in less or more light, is left out of training with
  a mask. Brush reads them from `masks/`.
- Under 0.35 stops of difference nothing is touched: nobody would notice, and the pictures are not compressed again.

## Consequences

- On pictures that training never saw it is 1.2 dB closer to the real ones. See
  [the measurements](../measurements/phase-2.md).
- The scene needs fewer splats, because none are spent on haze, and it trains sooner.
- Places with very different lights look flatter than the video: that is the price of fitting them together. Part of the contrast
  and of the colour is given back at the end, the same for every picture (since 2027-01-02, up to 1.8 and 2 times).
- The colour of the light is evened out too. The app locks it, but a phone's own camera app changes it from a window to a lamp.
