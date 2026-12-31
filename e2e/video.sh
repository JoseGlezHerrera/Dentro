#!/usr/bin/env bash
# The synthetic walk every check uses, as heavy as a real video, so it travels in several parts.
#   video.sh VIDEO.mp4 EXTRA_BYTES
set -euo pipefail
"$(dirname "$(readlink -f "$0")")/../services/worker/tests/walk.sh" "$1"
# A box that players skip
python3 - "$1" "$2" <<'PYTHON'
import os, struct, sys
extra = int(sys.argv[2])
with open(sys.argv[1], "ab") as video:
    video.write(struct.pack(">I4s", extra + 8, b"free") + os.urandom(extra))
PYTHON
