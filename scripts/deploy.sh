#!/usr/bin/env bash
# Deploy an immutable image tag on the single EC2 host using host-side credentials.
# Invoked by SSM Run Command; never receives secrets on its command line.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/lib.sh"

[ "$#" -eq 1 ] || admosa_die "usage: deploy.sh <ecr-image-uri:commit-sha-tag>"
IMAGE="$1"

if ! [[ "$IMAGE" =~ ^[0-9]{12}\.dkr\.ecr\.[a-z0-9-]+\.amazonaws\.com/[a-z0-9._/-]+:[A-Za-z0-9_][A-Za-z0-9._-]{0,127}$ ]]; then
    admosa_die "image must be an immutable ECR image URI with a valid tag"
fi
if [[ "$IMAGE" == *":latest" ]]; then
    admosa_die "refusing to deploy the mutable latest tag"
fi

admosa_load_runtime
REGISTRY="${IMAGE%%/*}"

if [ -r "$ADMOSA_CURRENT_IMAGE_FILE" ]; then
    PREVIOUS="$(cat "$ADMOSA_CURRENT_IMAGE_FILE")"
    if [ -n "$PREVIOUS" ] && [ "$PREVIOUS" != "$IMAGE" ]; then
        printf '%s\n' "$PREVIOUS" > "$ADMOSA_PREVIOUS_IMAGE_FILE.tmp"
        mv "$ADMOSA_PREVIOUS_IMAGE_FILE.tmp" "$ADMOSA_PREVIOUS_IMAGE_FILE"
    fi
fi

export APP_IMAGE="$IMAGE"
admosa_log "deploying immutable image"

if ! aws ecr get-login-password --region "$AWS_REGION" \
    | docker login --username AWS --password-stdin "$REGISTRY" >/dev/null 2>&1; then
    admosa_die "ECR authentication failed"
fi

"${ADMOSA_COMPOSE[@]}" pull web
"${ADMOSA_COMPOSE[@]}" up -d --wait db
"$ADMOSA_DEPLOY_DIR/scripts/backup-db.sh" || admosa_die "pre-deployment database backup failed"
"${ADMOSA_COMPOSE[@]}" run --rm --no-deps web python manage.py migrate --noinput
"${ADMOSA_COMPOSE[@]}" run --rm --no-deps web python manage.py seed_demo
"${ADMOSA_COMPOSE[@]}" up -d --remove-orphans --wait --wait-timeout 180

printf '%s\n' "$IMAGE" > "$ADMOSA_CURRENT_IMAGE_FILE.tmp"
mv "$ADMOSA_CURRENT_IMAGE_FILE.tmp" "$ADMOSA_CURRENT_IMAGE_FILE"
admosa_log "deployment succeeded"
