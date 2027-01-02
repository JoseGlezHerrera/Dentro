# 14. Show what came out well

Date: 2027-01-02. Status: accepted.

## Context

People who open a link expect something that looks like a video, and the tour of the first real place had stains, smears and
long looks at the floor. The question was whether those marks could be taken out of the place, or whether the tour was showing it
from the wrong spots.

- **From where a picture was taken, the place looks almost like that picture.** A few centimetres and degrees away it still does,
  if other pictures saw the same. Where hardly any did, because the phone was too close, in front of a bare wall or turning fast,
  the trainer makes up the rest.
- **The tour went away from the recorded pictures by itself.** It was smoothed over so many of them that it cut the corners: half a
  metre in a garden.
- **It showed everything,** also the floor that people record on their way from one thing to the next.

What was tried to repair the place itself is in [the measurements](../measurements/phase-2.md#a-tour-that-looks-like-a-video).
**[Fixer](https://huggingface.co/nvidia/Fixer), a model by NVIDIA that cleans drawn views, was left out.** It runs on an AMD card
after some changes, in 1.4 s for each view. With enough strength to remove the stains it also removes the moss on the floor and the
plaster of the walls. With less, training again with 164 cleaned views changes nothing that can be measured, and the plants fade.

## Decision

1. **The worker says which pictures will not come out well:** those with less than 30 % of the matched points of a typical picture of
   the same place. It is known before training, and it costs nothing.
2. **The tour leaves them out, and the floor too:** what is tilted more than 40° down. It cuts there, as it already did where
   pictures were lost. No stretch under 4 seconds is left out or shown on its own. If less than a third of the tour would be left,
   the floor comes back, and if that is not enough, everything.
3. **The tour stays closer to what was recorded,** with half the smoothing. It moves a little more like a hand, by a centimetre or two.

Visitors can still walk to all those places. Only the tour stops taking them there.

## Consequences

- The yard's tour goes from 111 to 72 seconds, and none of its views is a smear.
- Places made before this have no marks for what came out badly. Their tours leave out the floor and stay closer to the recording.
- Somebody who walks freely still finds the same stains as before. Only recording those corners better takes them out.
- A tour with more cuts is less of a walk. In the yard there are five in 72 seconds.
