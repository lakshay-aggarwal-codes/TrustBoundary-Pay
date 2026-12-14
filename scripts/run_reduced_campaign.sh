#!/usr/bin/env bash
# Task 50 (lead-run, Ubuntu WSL2 bash): run the reduced campaign for the scope list fixed at gate C4.
# Usage: scripts/run_reduced_campaign.sh <scope-list-file> [seeds, default 1,2,3] [dry]
# The scope list is the lead's file (one scenario ID or Mxx per line); this script never invents one.
set -euo pipefail
scope="${1:?usage: $0 <scope-list-file> [seeds] [dry]}"
seeds="${2:-1,2,3}"
mode="${3:-run}"
cd "$(git rev-parse --show-toplevel)"
[ -f "$scope" ] || { echo "missing scope list: $scope" >&2; exit 2; }
git branch --show-current
git status --porcelain
sha256sum contracts/CONTRACT.md | grep -q '^84f0efb1c5b2e0a280c8c344e51355379128606530149a71601eb2f3bf8d2a59 ' \
  || { echo "contract SHA mismatch" >&2; exit 2; }
PY=".venv/bin/python"; [ -x "$PY" ] || PY=python3
export PYTHONPATH=src
[ -f .env ] || { echo ".env missing, run make env" >&2; exit 2; }
set -a; . ./.env; set +a
id="reduced-$(date -u +%Y%m%dT%H%M%SZ)-$(git rev-parse --short HEAD)"
if [ "$mode" = "dry" ]; then
  "$PY" scripts/campaign.py --dry-run --list-file "$scope" --seeds "$seeds" --campaign-id "$id-dry" \
    --runs-dir "$(mktemp -d)/runs" --out "$(mktemp -d)" || true
  exit 0
fi
make up
rc=0
"$PY" scripts/campaign.py --list-file "$scope" --seeds "$seeds" --campaign-id "$id" --clear-runs || rc=$?
"$PY" scripts/campaign_summary.py
echo "campaign exit code: $rc (0 clean, 1 gaps, 2 setup error)"
