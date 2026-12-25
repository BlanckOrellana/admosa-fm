#!/usr/bin/env bash
# Daily logical PostgreSQL backup to private versioned S3.
# The Terraform lifecycle policy expires database-backups/ objects after 30 days.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/lib.sh"

umask 077
admosa_load_runtime

TMP_FILE="$(mktemp "${TMPDIR:-/tmp}/admosa-db-backup.XXXXXX")"
trap 'rm -f "$TMP_FILE"' EXIT

if ! "${ADMOSA_COMPOSE[@]}" exec -T db \
    pg_dump -U "$POSTGRES_USER" -d "$POSTGRES_DB" --format=custom >"$TMP_FILE" 2>/dev/null; then
    admosa_die "database dump failed"
fi

TIMESTAMP="$(date -u +%Y%m%dT%H%M%SZ)"
KEY="database-backups/admosa-$TIMESTAMP.dump"

if ! aws s3 cp "$TMP_FILE" "s3://$S3_BUCKET_NAME/$KEY" \
    --region "$AWS_REGION" --sse AES256 --only-show-errors >/dev/null 2>&1; then
    admosa_die "backup upload failed"
fi

admosa_log "database backup uploaded"
