#!/usr/bin/env bash
# Invites for the published site, from this computer.
#   ./admin.sh invite "neighbours" --days 30    prints a link, only once
#   ./admin.sh list
#   ./admin.sh revoke ID
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")/services/api"
set -a
# shellcheck source=/dev/null
source "${XDG_CONFIG_HOME:-$HOME/.config}/dentro/production.env"
set +a
if [[ "${1:-}" == invite ]]; then
  echo "$DENTRO_SITE/nuevo#$(.venv/bin/python -m dentro_api.admin "$@")"
else
  exec .venv/bin/python -m dentro_api.admin "$@"
fi
