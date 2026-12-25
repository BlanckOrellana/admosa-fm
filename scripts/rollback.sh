#!/usr/bin/env bash
# Roll back to the previously deployed known-good image tag.
# Database migrations are not reversed; verify schema compatibility first.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/lib.sh"

[ -r "$ADMOSA_PREVIOUS_IMAGE_FILE" ] || admosa_die "no previous image tag is recorded"
PREVIOUS_IMAGE="$(cat "$ADMOSA_PREVIOUS_IMAGE_FILE")"
[ -n "$PREVIOUS_IMAGE" ] || admosa_die "previous image tag is empty"

admosa_load_runtime
CURRENT_IMAGE="$(cat "$ADMOSA_CURRENT_IMAGE_FILE" 2>/dev/null || true)"
export APP_IMAGE="$PREVIOUS_IMAGE"

REGISTRY="${PREVIOUS_IMAGE%%/*}"
if ! aws ecr get-login-password --region "$AWS_REGION" \
    | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null 2>&1; then
    admosa_die "ECR authentication failed"
fi

"${ADMOSA_COMPOSE[@]}" pull web
"${ADMOSA_COMPOSE[@]}" up -d --remove-orphans --wait --wait-timeout 180

printf '%s\n' "$PREVIOUS_IMAGE" > "$ADMOSA_CURRENT_IMAGE_FILE.tmp"
mv "$ADMOSA_CURRENT_IMAGE_FILE.tmp" "$ADMOSA_CURRENT_IMAGE_FILE"
if [ -n "$CURRENT_IMAGE" ]; then
    printf '%s\n' "$CURRENT_IMAGE" > "$ADMOSA_PREVIOUS_IMAGE_FILE.tmp"
    mv "$ADMOSA_PREVIOUS_IMAGE_FILE.tmp" "$ADMOSA_PREVIOUS_IMAGE_FILE"
fi
admosa_log "rollback completed"
