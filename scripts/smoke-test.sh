#!/usr/bin/env bash
# Public post-deploy checks. Does not authenticate or mutate application data.
# Usage: smoke-test.sh https://demo.example.org

set -euo pipefail

[ "$#" -eq 1 ] || {
    echo "usage: smoke-test.sh <https-base-url>" >&2
    exit 2
}
BASE_URL="${1%/}"
[[ "$BASE_URL" == https://* ]] || {
    echo "base URL must use https://" >&2
    exit 2
}

fail() {
    echo "smoke test failed: $1" >&2
    exit 1
}

HEALTH_HEADERS="$(mktemp)"
HEALTH_BODY="$(mktemp)"
LOGIN_HEADERS="$(mktemp)"
trap 'rm -f "$HEALTH_HEADERS" "$HEALTH_BODY" "$LOGIN_HEADERS"' EXIT

STATUS="$(curl -sS -D "$HEALTH_HEADERS" -o "$HEALTH_BODY" -w '%{http_code}' "$BASE_URL/healthz")"
[ "$STATUS" = "200" ] || fail "health endpoint returned $STATUS"
grep -q '"status": *"ok"' "$HEALTH_BODY" || fail "health payload is not ok"
grep -qi '^content-security-policy:' "$HEALTH_HEADERS" || fail "missing CSP header"
grep -qi '^x-content-type-options: *nosniff' "$HEALTH_HEADERS" || fail "missing nosniff"
grep -qi '^x-frame-options: *DENY' "$HEALTH_HEADERS" || fail "missing frame deny"

STATUS="$(curl -sS -D "$LOGIN_HEADERS" -o /dev/null -w '%{http_code}' "$BASE_URL/accounts/login/")"
[ "$STATUS" = "200" ] || fail "login page returned $STATUS"
grep -qi '^content-security-policy:' "$LOGIN_HEADERS" || fail "login missing CSP"

STATUS="$(curl -sS -o /dev/null -w '%{http_code}' "$BASE_URL/files/")"
[ "$STATUS" = "302" ] || fail "unauthenticated files page returned $STATUS"
STATUS="$(curl -sS -o /dev/null -w '%{http_code}' "$BASE_URL/manage/users/")"
[ "$STATUS" = "302" ] || fail "unauthenticated management page returned $STATUS"

echo "smoke test passed"
