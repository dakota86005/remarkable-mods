#!/bin/bash
# Run one step of the Nomad ink test on the droplet, as root:
#   curl -fsSL <raw url of this file> | bash -s <upload|check|update|cleanup>
# Uses the relay's reMarkable token from /etc/paper-inbox/env; changes nothing else.
set -euo pipefail
step="${1:?step: upload, check, update or cleanup}"
dir=/root/nomad-inktest
mkdir -p "$dir"
curl -fsSL https://raw.githubusercontent.com/dakota86005/remarkable-mods/claude/project-thread-6ykve8/relay/inbox/scripts/nomad-inktest.mjs -o "$dir/inktest.mjs"
set -a; . /etc/paper-inbox/env; set +a
export INKTEST_DIR="$dir" RMAPI_JS=/opt/paper-inbox/relay/inbox/node_modules/rmapi-js/dist/index.js
echo "Nomad ink test: $step ($(date -u +%FT%TZ))"
node "$dir/inktest.mjs" "$step"
