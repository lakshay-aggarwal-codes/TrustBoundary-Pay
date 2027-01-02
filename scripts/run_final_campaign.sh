#!/usr/bin/env bash
# Task 80 (lead-run). Usage: bash scripts/run_final_campaign.sh check|a|b
# a, b: two full passes on one clean commit, each its own chunk. Rerun an interrupted pass from its start.
# Everything is written under artifacts/final/ (ignored); after b the results of pass a go to results/.
set -euo pipefail
mode="${1:?usage: $0 check|a|b}"
cd "$(git rev-parse --show-toplevel)"
PY=".venv/bin/python"; [ -x "$PY" ] || PY=python3
export PYTHONPATH=src
if [ "$mode" = check ]; then exec "$PY" scripts/check_failed_cells.py; fi
[ "$mode" = a ] || [ "$mode" = b ] || { echo "usage: $0 check|a|b" >&2; exit 2; }
[ -z "$(git status --porcelain)" ] || { echo "STOP: working tree not clean" >&2; git status --porcelain; exit 2; }
sha="$(git rev-parse HEAD)"; root=artifacts/final
mkdir -p "$root"
if [ "$mode" = a ]; then
  echo "$sha" > "$root/sha"
else
  [ -f "$root/a/out/campaign.json" ] || { echo "STOP: run pass a first" >&2; exit 2; }
  [ "$(cat "$root/sha")" = "$sha" ] || { echo "STOP: HEAD differs from the pass a commit" >&2; exit 2; }
fi
[ -f .env ] || { echo "STOP: .env missing, run make env" >&2; exit 2; }
set -a; . ./.env; set +a
make up
rc=0
"$PY" scripts/campaign.py --list-file docs/campaign/final_scope.txt --seeds 1,2,3 \
  --campaign-id "final-$mode-${sha:0:7}" --runs-dir "$root/$mode/runs" --out "$root/$mode/out" --clear-runs || rc=$?
[ "$rc" -le 1 ] || { echo "STOP: campaign setup error" >&2; exit "$rc"; }
bundles=0; bash scripts/check_bundles.sh "$root/$mode/runs" || bundles=$?
grep -q '"git_dirty": false' "$root/$mode/out/campaign.json" || { echo "STOP: campaign.json says dirty" >&2; exit 1; }
if [ "$mode" = a ]; then
  echo "PASS A DONE sha=$sha campaign_rc=$rc bundles_rc=$bundles"
  exit 0
fi
diff_rc=0
"$PY" scripts/diff_verdicts.py "$root/a/runs" "$root/b/runs" | tee "$root/diff.txt" || diff_rc=$?
[ -f "$root/a/out/assurance.json" ] || { echo "STOP: $root/a/out/assurance.json is missing" >&2; exit 1; }
cp "$root"/a/out/{results.json,results.md,campaign.json,campaign.md,assurance.json} results/
"$PY" scripts/campaign_summary.py
echo "PASS B DONE sha=$sha campaign_rc=$rc bundles_rc=$bundles diff_rc=$diff_rc"
