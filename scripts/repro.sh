#!/usr/bin/env bash
# Task 88: run the campaign scope twice on one clean commit and compare the verdicts.
# Usage: make repro   (or: bash scripts/repro.sh)
# Env:   REPRO_SCOPE (default docs/campaign/final_scope.txt), REPRO_SEEDS (default 1,2,3),
#        REPRO_UP=0 to use services that are already running instead of `make up`.
# Everything is written under artifacts/repro/ (ignored). PASS means: in both passes every run has a bundle
# and a verdict, and the two sets of verdicts are equal. It does not mean that every scenario passed.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
PY=".venv/bin/python"; [ -x "$PY" ] || PY=python3
export PYTHONPATH=src
scope="${REPRO_SCOPE:-docs/campaign/final_scope.txt}"; seeds="${REPRO_SEEDS:-1,2,3}"; root=artifacts/repro

fail() { echo "REPRO FAIL: $*"; exit 1; }

[ -f "$scope" ] || fail "no scope file $scope"
[ -z "$(git status --porcelain)" ] || fail "working tree not clean"
sha="$(git rev-parse HEAD)"
if [ "${REPRO_UP:-1}" = 1 ]; then
  [ -f .env ] || make env
  set -a; . ./.env; set +a
  make up
fi
rm -rf "$root"; mkdir -p "$root"

for pass in a b; do
  rc=0
  "$PY" scripts/campaign.py --list-file "$scope" --seeds "$seeds" --campaign-id "repro-$pass-${sha:0:7}" \
    --runs-dir "$root/$pass/runs" --out "$root/$pass/out" --clear-runs || rc=$?
  [ "$rc" -le 1 ] || fail "pass $pass: campaign setup error (exit $rc)"
  echo "$rc" > "$root/$pass/campaign_rc"
  line="$(bash scripts/check_bundles.sh "$root/$pass/runs")" || { echo "$line"; fail "pass $pass: a run has no bundle"; }
  echo "$line"
  read -r runs bundles verdicts < <(sed -n 's/.*run\.json=\([0-9]*\) bundle\.json=\([0-9]*\) verdict\.json=\([0-9]*\).*/\1 \2 \3/p' <<<"$line")
  [ "$runs" -gt 0 ] || fail "pass $pass: no runs, nothing to compare"
  [ "$bundles" = "$runs" ] && [ "$verdicts" = "$runs" ] || fail "pass $pass: runs=$runs bundles=$bundles verdicts=$verdicts"
done

"$PY" scripts/diff_verdicts.py "$root/a/runs" "$root/b/runs" | tee "$root/diff.txt" || fail "verdicts differ, see $root/diff.txt"
[ "$(git rev-parse HEAD)" = "$sha" ] || fail "HEAD moved during the run"
echo "REPRO PASS sha=$sha scope=$scope seeds=$seeds campaign_rc=$(cat "$root/a/campaign_rc"),$(cat "$root/b/campaign_rc")"
