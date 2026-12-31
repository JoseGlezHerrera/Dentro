#!/usr/bin/env bash
# All of Dentro on this computer: database, storage, API, pages and worker. Nothing outside it can connect.
#   ./local.sh            opens at http://localhost:8000
#   ./local.sh --phone    and also on the phone plugged in by USB, at the same address
#
# What people send is kept in DATA between one time and the next. DATA=none keeps nothing.
# PORT, FILES_PORT and PG_PORT change the ports.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"

data="${DATA:-${XDG_DATA_HOME:-$HOME/.local/share}/dentro/local}"
port="${PORT:-8000}" files_port="${FILES_PORT:-9000}" pg_port="${PG_PORT:-54320}"
name="dentro-local-$port"
python="$PWD/services/api/.venv/bin/python"

[[ -x "$python" ]] || (cd services/api && uv sync --frozen --quiet)
[[ -f apps/dist/index.html ]] || apps/build.sh

api='' worker=''
stop() {
  trap - EXIT
  # The worker first: it gives back the job it has, and the API has to be there to take it.
  for one in $worker $api; do { kill "$one" && wait "$one"; } 2>/dev/null || true; done
  services/api/services.sh down "$name"
}
trap stop EXIT
trap exit INT TERM

new_secret() { "$python" -c 'import secrets; print(secrets.token_hex(32))'; }
if [[ "$data" == none ]]; then
  DENTRO_SECRET="$(new_secret)" DENTRO_WORKER_TOKEN="$(new_secret)"
  variables="$(DATA='' services/api/services.sh up "$name" "$pg_port" "$files_port" 2>/dev/null)"
else
  mkdir -p "$data"
  [[ -f "$data/secrets" ]] || (umask 077 && printf 'DENTRO_SECRET=%s\nDENTRO_WORKER_TOKEN=%s\n' "$(new_secret)" "$(new_secret)" >"$data/secrets")
  # shellcheck source=/dev/null
  source "$data/secrets"
  variables="$(DATA="$data" services/api/services.sh up "$name" "$pg_port" "$files_port" 2>/dev/null)"
fi
eval "$variables"
export DENTRO_SECRET DENTRO_WORKER_TOKEN DENTRO_STATIC="$PWD/apps/dist" DENTRO_API="http://localhost:$port"
export DENTRO_PLACES_PER_DAY="${DENTRO_PLACES_PER_DAY:-50}" DENTRO_STORAGE_BYTES="${DENTRO_STORAGE_BYTES:-50000000000}"

cd services/api
"$python" -m alembic upgrade head 2>/dev/null
"$python" -m dentro_api.admin prepare-storage "http://localhost:$port" >/dev/null
code="$("$python" -m dentro_api.admin invite "local.sh" --places-per-day 50 --days 1)"
"$python" -m uvicorn dentro_api.main:create_app --factory --host 127.0.0.1 --port "$port" --no-access-log --log-level warning &
api=$!
cd ../..
for _ in $(seq 100); do
  (exec 3<>"/dev/tcp/127.0.0.1/$port") 2>/dev/null && break
  sleep 0.1
done

echo "Open  http://localhost:$port/nuevo#$code"
echo "Stop  Ctrl+C"
if [[ "${1:-}" == --phone ]]; then
  adb reverse "tcp:$port" "tcp:$port" >/dev/null
  adb reverse "tcp:$files_port" "tcp:$files_port" >/dev/null
  adb shell am start -a android.intent.action.VIEW -d "http://localhost:$port/nuevo#$code" >/dev/null
fi

./dentro work &
worker=$!
wait -n "$api" "$worker"
