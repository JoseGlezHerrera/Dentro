#!/usr/bin/env bash
# Installs everything phase 0 needs inside your user account. Safe to run again.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

data="${DENTRO_DATA:-$HOME/.local/share/dentro}"
mkdir -p "$data/bin"

echo "Building the COLMAP image"
nice -n 10 podman build --pull=missing --tag localhost/dentro-colmap:4.2.1 --file colmap/Containerfile colmap

if [[ ! -x "$data/bin/brush-cli" || "${1:-}" == "--rebuild-brush" ]]; then
  echo "Building Brush (about 6 minutes on 12 threads)"
  nice -n 19 podman build --pull=missing --cpu-period=100000 --cpu-quota=1200000 --memory=12g \
    --output "type=local,dest=$data/bin" --file brush/Containerfile brush
fi

echo "Installing the conversion tools and the page"
npm ci --prefix tools --ignore-scripts --no-fund --no-audit
npm ci --prefix viewer --ignore-scripts --no-fund --no-audit
npm run build --prefix viewer

./dentro doctor
