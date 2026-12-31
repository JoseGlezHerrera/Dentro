#!/usr/bin/env bash
# Builds what the worker needs, inside your user account. Safe to run again.
#   setup.sh          everything, with Brush for the graphics card (about 7 minutes the first time)
#   setup.sh --no-gpu enough to run the tests on a machine without one
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

jobs="$(($(nproc) > 4 ? $(nproc) / 2 : $(nproc)))"
target=trainer
[[ "${1:-}" == "--no-gpu" ]] && target=splats

build() { nice -n 10 podman build --quiet --pull=missing --build-arg "JOBS=$jobs" --tag "$@"; }
echo "Building the containers: video, camera solver, and $target"
build localhost/dentro-video:9.0.3 --file containers/video/Containerfile containers/video & video=$!
build localhost/dentro-colmap:4.2.1 --file containers/colmap/Containerfile containers/colmap & colmap=$!
build localhost/dentro-gpu:1 --target "$target" --file containers/gpu/Containerfile containers/gpu & gpu=$!
wait $video && wait $colmap && wait $gpu
