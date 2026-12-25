#!/usr/bin/env bash
# Shared runtime helpers for host-side deployment scripts.
# Production configuration and secrets are loaded from SSM Parameter Store.
# shellcheck disable=SC2034

set -euo pipefail

ADMOSA_APP_DIR="${ADMOSA_APP_DIR:-/opt/admosa}"
ADMOSA_DEPLOY_DIR="${ADMOSA_DEPLOY_DIR:-$ADMOSA_APP_DIR/deploy}"
ADMOSA_CONFIG_FILE="${ADMOSA_CONFIG_FILE:-$ADMOSA_APP_DIR/config.env}"
ADMOSA_CURRENT_IMAGE_FILE="$ADMOSA_APP_DIR/current_image"
ADMOSA_PREVIOUS_IMAGE_FILE="$ADMOSA_APP_DIR/previous_image"

admosa_log() {
    printf '%s %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)" "$*" >&2
}

admosa_die() {
    admosa_log "ERROR: $*"
    exit 1
}

admosa_require_command() {
    command -v "$1" >/dev/null 2>&1 || admosa_die "required command not found: $1"
}

admosa_get_parameter() {
    local name="$1"
    local value
    if ! value="$(aws ssm get-parameter \
        --name "$ADMOSA_SSM_PREFIX/$name" \
        --with-decryption \
        --query 'Parameter.Value' \
        --output text 2>/dev/null)"; then
        admosa_die "could not read SSM parameter $ADMOSA_SSM_PREFIX/$name"
    fi
    [ -n "$value" ] || admosa_die "SSM parameter $ADMOSA_SSM_PREFIX/$name is empty"
    printf '%s' "$value"
}

admosa_load_runtime() {
    admosa_require_command aws
    admosa_require_command docker
    [ -r "$ADMOSA_CONFIG_FILE" ] || admosa_die "missing $ADMOSA_CONFIG_FILE"
    [ -r "$ADMOSA_DEPLOY_DIR/compose.yaml" ] || admosa_die "missing compose configuration"

    set -a
    # config.env contains only non-secret runtime configuration.
    # shellcheck source=/dev/null
    source "$ADMOSA_CONFIG_FILE"
    set +a

    : "${SSM_PARAMETER_PREFIX:?SSM_PARAMETER_PREFIX is missing from config.env}"
    export ADMOSA_SSM_PREFIX="${SSM_PARAMETER_PREFIX%/}"

    DJANGO_SECRET_KEY="$(admosa_get_parameter django_secret_key)"
    POSTGRES_PASSWORD="$(admosa_get_parameter postgres_password)"
    DEMO_USER_PASSWORD="$(admosa_get_parameter demo_user_password)"
    DEMO_ADMIN_PASSWORD="$(admosa_get_parameter demo_admin_password)"
    export DJANGO_SECRET_KEY POSTGRES_PASSWORD DEMO_USER_PASSWORD DEMO_ADMIN_PASSWORD

    if [ -r "$ADMOSA_CURRENT_IMAGE_FILE" ]; then
        APP_IMAGE="$(cat "$ADMOSA_CURRENT_IMAGE_FILE")"
    else
        APP_IMAGE="${APP_IMAGE:-admosa-web:local}"
    fi
    export APP_IMAGE

    ADMOSA_COMPOSE=(
        docker compose
        --file "$ADMOSA_DEPLOY_DIR/compose.yaml"
        --file "$ADMOSA_DEPLOY_DIR/compose.aws.yaml"
    )
}
