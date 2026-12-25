#!/usr/bin/env bash
# Restore a backup into a new, empty database for verification or recovery.
# Usage: restore-db.sh <database-backups/object.dump> <new_database_name>

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
# shellcheck source=scripts/lib.sh
source "$SCRIPT_DIR/lib.sh"

[ "$#" -eq 2 ] || admosa_die "usage: restore-db.sh <backup-key> <new-database-name>"
KEY="$1"
TARGET_DB="$2"

if ! [[ "$KEY" =~ ^database-backups/[A-Za-z0-9._-]+\.dump$ ]]; then
    admosa_die "backup key must match database-backups/<name>.dump"
fi
if ! [[ "$TARGET_DB" =~ ^[a-z_][a-z0-9_]{0,62}$ ]]; then
    admosa_die "target database must be a lowercase PostgreSQL identifier"
fi
if [ "$TARGET_DB" = "postgres" ]; then
    admosa_die "refusing to restore into the maintenance database"
fi

umask 077
admosa_load_runtime

if "${ADMOSA_COMPOSE[@]}" exec -T db \
    psql -U "$POSTGRES_USER" -d postgres -tAc \
    "SELECT 1 FROM pg_database WHERE datname = '$TARGET_DB'" 2>/dev/null | grep -q 1; then
    admosa_die "target database already exists; choose a new database name"
fi

TMP_FILE="$(mktemp "${TMPDIR:-/tmp}/admosa-db-restore.XXXXXX")"
trap 'rm -f "$TMP_FILE"' EXIT

if ! aws s3 cp "s3://$S3_BUCKET_NAME/$KEY" "$TMP_FILE" \
    --region "$AWS_REGION" --only-show-errors >/dev/null 2>&1; then
    admosa_die "backup download failed"
fi

if ! "${ADMOSA_COMPOSE[@]}" exec -T db \
    createdb -U "$POSTGRES_USER" "$TARGET_DB" >/dev/null 2>&1; then
    admosa_die "could not create restore target"
fi
if ! "${ADMOSA_COMPOSE[@]}" exec -T db \
    pg_restore -U "$POSTGRES_USER" -d "$TARGET_DB" --no-owner --no-privileges \
    <"$TMP_FILE" >/dev/null 2>&1; then
    admosa_die "restore failed; inspect and remove the partial target database"
fi

admosa_log "database restore completed into new target database"
