# 13. Describe the lens in full, and only believe what is tied

Date: 2027-01-02. Status: accepted.

## Context

The first real place looked soft, and no recipe for training fixed it. The reason was in the step before: the map of where
each picture was taken from.

- **The lens.** COLMAP was told to look for a lens with one number of distortion and its middle in the middle of the picture.
  The phone's own camera app straightens its videos and that is enough. What the app records comes straight from the camera,
  and was up to a pixel off in waves. Training turns that pixel into blur.
- **Pictures out of place.** 376 of 400 pictures had a position, but two groups of them, 25 in all, were tied to each other and
  not to the rest. Seven of them had ended up 46 km away. Nothing said so: each one saw enough points.
- **It is not the same every time.** The global mapper gives something a little different on each run, with the same video. In
  one of them, five pictures of the yard ended up to 27 metres away, and they were tied to the rest. The tour began there.

| | What happened |
| --- | --- |
| Look for the whole lens from the start | The global mapper finds nothing at all |
| The incremental mapper | It breaks long walks into several pieces |
| More pictures: 821 instead of 400 | It takes four times longer to place them, and the result is 1 dB worse |
| **Map with the simple lens, and then refine** | 100 s on the processor |

## Decision

**After the mapper, `refine.py` makes its map better in three steps.**

1. **What nothing ties to the rest leaves.** Two pictures are tied if they share 15 points. Two groups are also believed if
   three of every four matches between them fall where the map says, and there are at least eight: a door or a bare wall
   leaves few points, and both sides of it may be well placed. In a video, the pictures that leap away from the ones taken
   right before and after them leave too, if they are fewer than 15 in a row. When the phone turns without moving, the points
   it sees say which way it looks and not where it is.
2. **The lens is described in full,** with its own middle and up to eight numbers of distortion, moving pictures and points
   along with it. Each step up has to leave 5 % less error than the one before, or it stays as it was. The same if the
   corners of the picture fold or the lens makes no sense.
3. **The lost ones come back,** from the points they see or from what they share with their neighbours. They stay only if
   they end up tied to the rest.

**And the tour cuts where pictures are still missing.** It used to go in a straight line from the last picture before the gap to
the first one after it, through the clothes line and the plants. The scene now says which pictures come after a gap. If the view
there is far from the one before, the tour fades out and in, as films do, and nobody can stand in between.

## Consequences

- In that yard a typical point is 0.35 pixels from where it should be, instead of 0.70. On pictures that training never saw,
  the result is 1.2 dB closer and has two thirds more fine detail. See [the measurements](../measurements/phase-2.md).
- In the same yard the part of the tour that shows what nobody recorded went from 34 to 15 %.
- A living room recorded by the phone's own app and a garden from a good camera come out the same. The whole lens explains
  nothing more there, and they keep the simple one. Without that condition the garden was 0.25 dB worse.
- What the service calls "placed" is now true. A recording that used to look complete may now get a warning.
- A stretch that was lost because the phone turned in front of a bare wall is still lost if nothing ties it. The app knows
  where the phone was all the time: sending that along with the video is the next thing to try.
