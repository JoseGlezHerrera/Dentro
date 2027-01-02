#!/usr/bin/env bash
# Every check that needs neither a graphics card nor real footage, side by side.
# Set BROWSER (for example BROWSER=chromium) to also use the page in a real browser.
set -uo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

apps="$PWD/../../apps"
threads="$(($(nproc) > 8 ? 8 : $(nproc)))"
export DENTRO_TRAINER=points DENTRO_SPLAT_GPU=cpu
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
solver() {
  podman run --rm -i --network=none --read-only --cap-drop=all --security-opt=label=disable --tmpfs=/dev/shm \
    --env=PYTHONPATH=/opt/solver:/tests --env=OPENBLAS_NUM_THREADS=1 --volume="$PWD/tests:/tests:ro" \
    --volume="$work:/data:ro" --entrypoint=python "${DENTRO_SOLVER_IMAGE:-localhost/dentro-colmap:4.2.1}" "$@"
}

geometry() { solver /tests/test_geometry.py && solver /tests/test_light.py && solver /tests/test_refine.py && solver /tests/test_solve.py; }
pipeline() { python3 -B tests/test_pipeline.py; }
runner() { python3 -B tests/test_runner.py; }
viewer() { npm run --silent check --prefix "$apps/viewer" && npm run --silent test --prefix "$apps/viewer"; }

walk() { tests/walk.sh "$work/room.mp4"; }
still_walk() { tests/walk.sh "$work/still.mp4" still; }
build() {
  DENTRO_DATA="$work/$1" ../../dentro build "$work/room.mp4" \
    --mapper "$1" --threads "$threads" --sizes 10000 1000000 --keep-floaters \
    --credit "Somebody" https://example.org/room --credit "CC BY 4.0" https://example.org/licence "${@:2}" &&
    solver /tests/check_room.py "/data/$1/scenes/room/cameras/cameras.json" "/data/$1/scenes/room/frames/times.json"
}
page() {
  DENTRO_DATA="$work/global" ../../dentro serve --port 8123 & local server=$!
  sleep 1
  node "$apps/viewer/tests/page.check.ts" http://127.0.0.1:8123 "${SCREENSHOTS:-$work/screenshots}"
  local code=$?
  kill "$server"
  return $code
}
global() { build global --runs 2 && { [[ -z "${BROWSER:-}" ]] || page; }; }
incremental() { build incremental --until cameras; }
still() { # turning on the spot looks right on the phone, and has to be refused
  DENTRO_DATA="$work/still" ../../dentro build "$work/still.mp4" --threads "$threads" --until cameras 2>&1 | tee "$work/still.txt"
  grep -q "without moving from the spot" "$work/still.txt"
}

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
together geometry pipeline runner viewer walk still_walk
[[ $failed == 1 ]] || together global incremental still
exit $failed
