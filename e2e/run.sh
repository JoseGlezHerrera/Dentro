#!/usr/bin/env bash
# The whole journey, as two people would live it: one sends a video from a phone and shares it, the other opens the link.
# Needs a browser (BROWSER, chromium by default), ffmpeg, podman and the worker's images. No graphics card.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

work="$(mktemp -d)"
server=
finish() {
  [[ -z "$server" ]] || { kill "$server" && wait "$server"; } 2>/dev/null || true
  rm -rf "$work"
}
trap finish EXIT

free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
export DATA=none DENTRO_DATA="$work/worker" DENTRO_TRAINER=points DENTRO_SPLAT_GPU=cpu
PORT="$(free_port)" FILES_PORT="$(free_port)" PG_PORT="$(free_port)"
export PORT FILES_PORT PG_PORT DENTRO_PART_BYTES=5242880

make_video() {
  services/worker/tests/walk.sh "$work/room.mp4"
  # A box that players skip makes it as heavy as a real one, so it travels in several parts.
  python3 - "$work/room.mp4" <<'PYTHON'
import os, struct, sys
with open(sys.argv[1], "ab") as video:
    video.write(struct.pack(">I4s", 24_000_008, b"free") + os.urandom(24_000_000))
PYTHON
}
make_video & video=$!
apps/build.sh
./local.sh >"$work/server.log" 2>&1 & server=$!
for _ in $(seq 300); do
  address="$(sed -n 's/^Open  //p' "$work/server.log")"
  [[ -z "$address" ]] || break
  kill -0 "$server" || { cat "$work/server.log"; exit 1; }
  sleep 0.2
done

wait "$video"
if node e2e/journey.ts "$address" "$work/room.mp4" "${SCREENSHOTS:-$work/screenshots}"; then exit 0; fi
echo "--- server and worker"
tail -n 40 "$work/server.log" | cut -c1-300
exit 1
