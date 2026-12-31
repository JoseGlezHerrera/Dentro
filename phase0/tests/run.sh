#!/usr/bin/env bash
# Every check that needs neither a graphics card nor real footage, side by side.
# Set BROWSER (for example BROWSER=chromium) to also use the page in a real browser.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
solver() {
  podman run --rm -i --network=none --read-only --cap-drop=all --security-opt=label=disable --tmpfs=/dev/shm \
    --env=PYTHONPATH=/opt/solver:/tests --env=OPENBLAS_NUM_THREADS=1 --volume="$PWD/tests:/tests:ro" \
    --volume="$work:/data:ro" --entrypoint=python localhost/dentro-colmap:4.2.1 "$@"
}

geometry() { solver /tests/test_geometry.py; }
pipeline() { python3 -B tests/test_pipeline.py; }
viewer() { npm run --silent check --prefix viewer && npm run --silent test --prefix viewer; }

# A synthetic walk with a known path. Three of every five frames are blurred on purpose.
walk() {
  solver /tests/synthetic_room.py | ffmpeg -nostdin -v error -f rawvideo -pix_fmt rgb24 -s 640x480 -r 15 -i - \
    -vf "gblur=sigma=4:enable='lt(mod(n,5),3)'" -c:v libx264 -crf 16 -pix_fmt yuv420p "$work/room.mp4"
}
build() {
  DENTRO_DATA="$work/$1" DENTRO_BRUSH="$PWD/tests/fake_brush.py" DENTRO_SPLAT_GPU=cpu ./dentro build "$work/room.mp4" \
    --mapper "$1" --threads 8 --sizes 10000 1000000 --keep-floaters \
    --credit "Somebody" https://example.org/room --credit "CC BY 4.0" https://example.org/licence "${@:2}" &&
    solver /tests/check_room.py "/data/$1/scenes/room/cameras/cameras.json" "/data/$1/scenes/room/frames/times.json"
}
page() {
  DENTRO_DATA="$work/global" ./dentro serve --port 8123 & local server=$!
  sleep 1
  node viewer/tests/page.check.ts http://127.0.0.1:8123 "${SCREENSHOTS:-$work/screenshots}"
  local code=$?
  kill "$server"
  return $code
}
global() { build global --runs 2 && { [[ -z "${BROWSER:-}" ]] || page; }; }
incremental() { build incremental --until cameras; }

failed=0
together() {
  local -A jobs=()
  for name in "$@"; do
    "$name" >"$work/$name.log" 2>&1 &
    jobs[$name]=$!
  done
  for name in "$@"; do
    if wait "${jobs[$name]}"; then echo "ok   $name"; else
      failed=1
      echo "BAD  $name"
      tail -n 30 "$work/$name.log" | cut -c1-300
    fi
  done
}
together geometry pipeline viewer walk
[[ $failed == 1 ]] || together global incremental
exit $failed
