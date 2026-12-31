#!/usr/bin/env bash
# Publishes the pages and the API on Vercel, and brings the database up to date. docs/deploy.md has the first steps.
#   ./deploy.sh            publishes
#   ./deploy.sh gather     only puts together what would be published, in dist/site
#   ./deploy.sh settings   sends Vercel the variables, for the next time it publishes
#   ./deploy.sh check      asks the published site whether everything answers as it should
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

settings="${XDG_CONFIG_HOME:-$HOME/.config}/dentro/production.env"
site=dist/site
read -ra vercel <<<"${VERCEL:-npx --yes vercel@69.12.0}"
export VERCEL_TELEMETRY_DISABLED=1

load() {
  [[ -f "$settings" ]] || { echo "Missing $settings. See docs/deploy.md" >&2; exit 1; }
  set -a
  # shellcheck source=/dev/null
  source "$settings"
  set +a
}
python() { (cd services/api && .venv/bin/python "$@"); }

app_pages() { grep --only-matching --perl-regexp '(?<=path: "/)[a-z]+(?=")' apps/mobile/src/router.ts; }

# Vercel looks for the pages before it builds anything, so they have to be there already. Tests and scripts stay here.
gather() {
  [[ -x services/api/.venv/bin/python ]] || (cd services/api && uv sync --frozen --quiet)
  apps/build.sh
  rm -rf "$site"
  mkdir -p "$site"
  cp -r services/api/{index.py,pyproject.toml,uv.lock} "$site/"
  mkdir "$site/dentro_api"
  (cd services/api && find dentro_api -name '*.py' -exec cp --parents -t "$OLDPWD/$site" {} +)
  cp -r apps/dist "$site/public"
  # Each address of the app gets a page of its own, so opening one does not wake the API up.
  local page
  for page in $(app_pages); do
    mkdir "$site/public/$page"
    cp apps/dist/index.html "$site/public/$page/"
  done
  echo 3.14 >"$site/.python-version"
  python -m dentro_api.vercel >"$site/vercel.json"
}

# The values travel through a pipe: on a command line, any program on this computer could read them.
# The database's address is not sent: Neon's integration puts it there, and changes it if it has to.
send_settings() {
  local name
  for name in $(compgen -v DENTRO_); do
    [[ "$name" =~ ^DENTRO_(SITE|PROJECT|DATABASE_URL)$ ]] && continue
    printf %s "${!name}" | "${vercel[@]}" env add "$name" --environment production --project "$DENTRO_PROJECT" --sensitive --force --yes
  done
}

# The address takes a few seconds to show what has just been published.
arrive() {
  local script
  script="$(grep -o '/assets/[^"]*\.js' apps/dist/index.html | head -1)"
  for _ in $(seq 30); do
    if curl --silent --max-time 10 "$DENTRO_SITE/" | grep --fixed-strings -- "$script" >/dev/null; then return; fi
    sleep 1
  done
  echo "After half a minute, $DENTRO_SITE still does not show this version" >&2
}

check() {
  local bad=0
  expect() { # what, pattern, curl arguments
    if curl --silent --show-error --max-time 30 "${@:3}" | tr -d '\r' | grep --extended-regexp --ignore-case -- "$2" >/dev/null; then
      echo "  ok   $1"
    else
      echo "  BAD  $1" && bad=1
    fi
  }
  expect "the home page" '<div id="app">' "$DENTRO_SITE/"
  local page
  for page in $(app_pages); do expect "/$page opens the app" '<div id="app">' "$DENTRO_SITE/$page"; done
  expect "an address that does not exist goes home" '^location: /$' --include "$DENTRO_SITE/no-such-thing"
  expect "the viewer" '<canvas id="view"' "$DENTRO_SITE/e/"
  expect "pages may only talk to our storage" "connect-src 'self' $DENTRO_S3_ENDPOINT " --head "$DENTRO_SITE/"
  expect "nothing is for search engines" '^x-robots-tag: noindex' --head "$DENTRO_SITE/e/"
  expect "built files are kept" '^cache-control: .*immutable' --head "$DENTRO_SITE$(grep -o '/assets/[^"]*\.js' apps/dist/index.html | head -1)"
  expect "the API turns strangers away" '"error":"no_key"' "$DENTRO_SITE/api/scene"
  expect "the API reaches the files" '"error":"not_found"' -H "Authorization: Bearer nobody" "$DENTRO_SITE/api/scene"
  expect "the API reaches the database" '"error":"not_found"' -H "Authorization: Bearer nobody" "$DENTRO_SITE/api/place"
  expect "the worker's door is locked" '"error":"no_key"' -X POST -H 'Content-Type: application/json' -d '{}' "$DENTRO_SITE/api/worker/claim"
  return "$bad"
}

case "${1:-publish}" in
  gather) load && gather ;;
  settings) load && send_settings ;;
  check) load && check ;;
  publish)
    load
    gather
    python -m alembic upgrade head
    "${vercel[@]}" deploy --cwd "$site" --project "$DENTRO_PROJECT" --prod --yes
    arrive
    check
    ;;
  *) sed -n '2,6s/^# *//p' "$0" && exit 1 ;;
esac
