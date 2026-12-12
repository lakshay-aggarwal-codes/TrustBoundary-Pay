#!/usr/bin/env bash
# Deterministic reset (contract section 1): POST /control/reset on executor, then rail, then upstream
# (consumers first), each with its own control token. Stops at the first failure.
# Environment: UPSTREAM_ADMIN_TOKEN RAIL_CONTROL_TOKEN EXECUTOR_CONTROL_TOKEN and the three URLs.
set -euo pipefail
: "${TBP_EXECUTOR_URL:=http://localhost:8003}" "${TBP_RAIL_URL:=http://localhost:8002}" "${TBP_UPSTREAM_URL:=http://localhost:8001}"

reset_one() { # name url token
  local name="$1" url="$2" token="$3" out
  [ -n "$token" ] || { echo "reset: token for $name is empty (run make env)" >&2; exit 2; }
  out="$(curl -sS --max-time 20 -X POST -H "Authorization: Bearer $token" -w ' http=%{http_code}' "$url/control/reset")"
  case "$out" in
    *http=200) echo "reset $name: ${out% http=*}" ;;
    *) echo "reset $name FAILED: $out" >&2; exit 1 ;;
  esac
}

reset_one executor "$TBP_EXECUTOR_URL" "${EXECUTOR_CONTROL_TOKEN:-}"
reset_one rail "$TBP_RAIL_URL" "${RAIL_CONTROL_TOKEN:-}"
reset_one upstream "$TBP_UPSTREAM_URL" "${UPSTREAM_ADMIN_TOKEN:-}"
