# 4. Every upload is a hostile file

Date: 2026-12-31. Status: accepted.

## Context

Strangers with an invite send files that are opened on a personal computer. Video decoders are large C programs that
parse whatever they are given, and sooner or later one of them has a flaw that nobody has reported yet.

## Decision

**No byte of an upload is opened outside a container.** Not even to look at its length.

| Limit | Value |
| --- | --- |
| Network | none |
| User | rootless, no capabilities, `no-new-privileges` |
| Disk | read-only, except the folder of that step and 1 GB of `/tmp` |
| Memory, processes, time | set for each step; a video gets 4 GB at most |
| Graphics card | only for training and conversion, which never see the upload itself, only pictures we wrote |

**Our own ffmpeg, with almost nothing in it.** It reads MP4 and MOV with H.264 or HEVC, writes JPEG and PNG, and only
knows the `file` and `pipe` protocols. A playlist disguised as an MP4 can neither read other files nor reach the
network, because the code for it is not there. It is 18 MB, built from a signed release.

**Checks at each door.** The browser looks at the size and length, to spare people an upload. The API signs the exact
size of every part, and looks at how the file begins. The worker checks format, length (10 s to 5 min), size (480 to
4096 pixels) and colour before it extracts anything.

**What leaves the container is new.** The pictures are encoded again, so location and any other hidden data stay
behind. The video is deleted from the computer as soon as the pictures are out, and from the storage when the job ends.

## Consequences

- Running in containers costs no speed: 3,000 training steps took 34.8 s inside and 34.5 s outside.
- The worker's output is checked too. The API only accepts the file names, sizes and fields it expects.
- A container shares the kernel with the computer. A kernel bug could still let something out. A virtual machine would
  be stronger, but it would have to give up the graphics card.
