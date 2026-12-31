#!/usr/bin/env bash
# PostgreSQL and an S3 store for development and tests, in containers that only this computer can reach.
#   services.sh up NAME PG_PORT S3_PORT    start them, and print the variables the API needs
#   services.sh down NAME                  stop them. Their data goes too, unless `up` was given DATA=folder
set -euo pipefail
postgres=docker.io/library/postgres:18-alpine
s3=ghcr.io/versity/versitygw:v1.12.0

up() {
  local name="$1" pg="$2" files="$3" pg_data s3_data
  if [[ -n "${DATA:-}" ]]; then
    mkdir -p "$DATA/postgres" "$DATA/files"
    pg_data=(--volume "$DATA/postgres:/var/lib/postgresql:Z,U") s3_data=(--volume "$DATA/files:/data:Z")
  else
    pg_data=(--tmpfs "/var/lib/postgresql:rw") s3_data=(--tmpfs "/data:rw")
  fi
  podman run --detach --rm --replace --name "$name-postgres" --publish "127.0.0.1:$pg:5432" \
    --env POSTGRES_PASSWORD=local --env POSTGRES_DB=dentro "${pg_data[@]}" "$postgres" >&2
  podman run --detach --rm --replace --name "$name-files" --publish "127.0.0.1:$files:7070" \
    --env ROOT_ACCESS_KEY=local --env ROOT_SECRET_KEY=local-secret "${s3_data[@]}" "$s3" --port :7070 posix /data >&2
  for _ in $(seq 100); do
    podman exec "$name-postgres" pg_isready --quiet --host 127.0.0.1 --username postgres && break
    sleep 0.2
  done
  cat <<VARIABLES
export DENTRO_DATABASE_URL=postgresql://postgres:local@127.0.0.1:$pg/dentro
export DENTRO_S3_ENDPOINT=http://localhost:$files
export DENTRO_S3_BUCKET=dentro
export DENTRO_S3_KEY=local
export DENTRO_S3_SECRET=local-secret
export DENTRO_S3_REGION=us-east-1
VARIABLES
}
down() { podman stop --time 5 "$1-postgres" "$1-files" >/dev/null 2>&1 || true; }

"$@"
