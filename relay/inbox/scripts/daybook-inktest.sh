#!/bin/bash
# Run one step of the Daybook ink test on the droplet, as root:
#   ssh root@<droplet> "curl -fsSL <raw url of this file> | bash -s <create|check|swap|restore|cleanup>"
# Uses the relay's reMarkable token from /etc/paper-inbox/env; changes nothing else.
set -euo pipefail
step="${1:?step: create, check, swap, restore or cleanup}"
dir=/root/daybook-inktest
mkdir -p "$dir"
curl -fsSL https://raw.githubusercontent.com/dakota86005/remarkable-mods/claude/project-thread-n47kig/relay/inbox/scripts/daybook-inktest.mjs -o "$dir/inktest.mjs"
set -a; . /etc/paper-inbox/env; set +a
export INKTEST_DIR="$dir" RMAPI_JS=/opt/paper-inbox/relay/inbox/node_modules/rmapi-js/dist/index.js
echo "Daybook ink test: $step ($(date -u +%FT%TZ))"
node "$dir/inktest.mjs" "$step"
