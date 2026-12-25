#!/usr/bin/env bash
# Run Docker Compose with the host runtime loaded (secrets stay in process env).
# Usage: compose.sh ps | logs --tail=100 web | exec db psql ...

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/lib.sh"

admosa_load_runtime
exec "${ADMOSA_COMPOSE[@]}" "$@"
