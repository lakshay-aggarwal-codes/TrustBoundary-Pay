#!/usr/bin/env bash
# Task 57: count run.json / bundle.json / verdict.json under a runs directory; list runs with no bundle.
# Usage: scripts/check_bundles.sh [runs-dir, default artifacts/runs]
# Exit 0 when every run.json has a bundle.json; 1 when any run id is missing its bundle; 2 on usage error.
set -euo pipefail
dir="${1:-artifacts/runs}"
[ -d "$dir" ] || { echo "no such runs directory: $dir" >&2; exit 2; }
runs=0; bundles=0; verdicts=0; missing=()
for d in "$dir"/*/; do
  [ -f "${d}run.json" ] || continue
  id="$(basename "$d")"
  runs=$((runs + 1))
  [ -f "${d}verdict.json" ] && verdicts=$((verdicts + 1))
  if [ -f "${d}bundle.json" ]; then bundles=$((bundles + 1)); else missing+=("$id"); fi
done
echo "runs_dir=$dir run.json=$runs bundle.json=$bundles verdict.json=$verdicts"
if [ "${#missing[@]}" -gt 0 ]; then
  echo "MISSING bundle.json for ${#missing[@]} run(s):"
  printf '  %s\n' "${missing[@]}"
  exit 1
fi
echo "OK: every run.json has a bundle.json"
