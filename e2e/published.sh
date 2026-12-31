#!/usr/bin/env bash
# The same journey through the published site: its pages, API, database and storage, with a worker of its own here.
# It leaves nothing behind, but it spends two of the day's places. Stop the usual worker first: it would take the video.
# Needs what e2e/run.sh needs, and ~/.config/dentro/production.env. No graphics card.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/.."

set -a
# shellcheck source=/dev/null
source "${XDG_CONFIG_HOME:-$HOME/.config}/dentro/production.env"
set +a

work="$(mktemp -d)"
label="journey $(date +%s)"
worker=
finish() {
  [[ -z "$worker" ]] || { kill "$worker" && wait "$worker"; } 2>/dev/null || true
  local invite
  invite="$(./admin.sh list | grep --fixed-strings "$label" | cut -d' ' -f1)" && ./admin.sh revoke "$invite" >/dev/null || true
  rm -rf "$work"
}
trap finish EXIT

# The published site takes parts of 16 MB, and the journey needs four.
e2e/video.sh "$work/room.mp4" 60000000
invitation="$(./admin.sh invite "$label" --days 1)"
export DENTRO_DATA="$work/worker"
DENTRO_API="$DENTRO_SITE" DENTRO_TRAINER=points DENTRO_SPLAT_GPU=cpu ./dentro work >"$work/worker.log" 2>&1 & worker=$!

if node e2e/journey.ts "$invitation" "$work/room.mp4" "${SCREENSHOTS:-$work/screenshots}"; then exit 0; fi
echo "--- worker"
tail -n 40 "$work/worker.log" | cut -c1-300
exit 1
