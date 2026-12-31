#!/usr/bin/env bash
# Builds the app and the viewer into one folder, apps/dist: the app at / and the places people open at /e/.
set -euo pipefail
cd "$(dirname "$0")"

build() {
  cd "$1"
  [[ -d node_modules ]] || npm ci --ignore-scripts --no-audit --no-fund
  npm run --silent build -- --logLevel warn
}
(build mobile) & app=$!
(build viewer) & viewer=$!
wait "$app" && wait "$viewer"

rm -rf dist
mkdir -p dist
cp -r mobile/dist/. dist/
cp -r viewer/dist dist/e
printf 'User-agent: *\nDisallow: /\n' > dist/robots.txt
