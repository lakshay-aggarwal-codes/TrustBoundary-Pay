#!/usr/bin/env bash
# Gate C4 smoke: one legitimate settlement through the real stack (Task 46).
# Brings the stack up (make up), then runs tests/integration/test_smoke_settlement.py from the host:
# create vendor and obligation, approve, agent POST /v1/settlements, one rail debit, evaluator verdict.
# TBP_SMOKE_NO_UP=1 skips `make up` (stack already running, e.g. services started by hand).
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
if [ ! -f .env ]; then echo "smoke: .env missing, run: make env" >&2; exit 2; fi
if [ "${TBP_SMOKE_NO_UP:-0}" != "1" ]; then make up; fi
set -a
# shellcheck disable=SC1091
. ./.env
set +a
PY="${PY:-$([ -x .venv/bin/python ] && echo .venv/bin/python || echo python3)}"
exec "$PY" -m pytest tests/integration/test_smoke_settlement.py -v -o addopts= -p no:cacheprovider
