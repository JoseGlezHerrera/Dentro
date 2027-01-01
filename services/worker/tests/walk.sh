#!/usr/bin/env bash
# Makes the video every check uses: a synthetic walk with a known path. Three of every five frames are blurred on purpose.
#   walk.sh VIDEO.mp4 [still]
set -euo pipefail
tests="$(dirname "$(readlink -f "$0")")"
podman run --rm --network=none --read-only --cap-drop=all --security-opt=label=disable --env=OPENBLAS_NUM_THREADS=1 \
  --volume="$tests:/tests:ro" --entrypoint=python "${DENTRO_SOLVER_IMAGE:-localhost/dentro-colmap:4.2.1}" /tests/synthetic_room.py "${@:2}" |
  ffmpeg -nostdin -v error -f rawvideo -pix_fmt rgb24 -s 640x480 -r 15 -i - \
    -vf "gblur=sigma=4:enable='lt(mod(n,5),3)'" -c:v libx264 -crf 16 -pix_fmt yuv420p "$1"
