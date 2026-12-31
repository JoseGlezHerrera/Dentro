#!/usr/bin/env bash
# The API's checks against a real PostgreSQL and a real S3 store that live as long as this script.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
run=(uv run --frozen --quiet)
command -v uv >/dev/null || run=(.venv/bin/python -m)
[[ "${run[0]}" == uv ]] && run+=(python -m)

free_port() { python3 -c 'import socket; s = socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1])'; }
name="dentro-test-$$"
trap './services.sh down "$name"' EXIT
variables="$(./services.sh up "$name" "$(free_port)" "$(free_port)" 2>/dev/null)"
eval "$variables"
export DENTRO_SECRET="a secret for tests only, long enough" DENTRO_WORKER_TOKEN="a worker token for tests, long enough"

"${run[@]}" ruff check .
"${run[@]}" ruff format --check .
"${run[@]}" mypy
"${run[@]}" alembic upgrade head
"${run[@]}" alembic check
"${run[@]}" pytest "$@"
