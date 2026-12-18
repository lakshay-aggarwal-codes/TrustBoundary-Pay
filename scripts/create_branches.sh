#!/usr/bin/env bash
# Create the long-lived area branches on GitHub once, from the current origin/integration.
# Usage: bash scripts/create_branches.sh          (creates the missing ones)
#        DRY=1 bash scripts/create_branches.sh    (only prints what it would do)
# Reads docs/plan/branches.tsv (column 2 = branch; many tasks share one branch). Safe to rerun.
set -euo pipefail
repo="${TBP_REPO:-/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay}"; base="${BASE:-integration}"
cd "$repo"
git fetch -q origin
manifest="docs/plan/branches.tsv"
git cat-file -e "origin/$base:$manifest" 2>/dev/null || { echo "STOP: $manifest is not on origin/$base yet; push the pack first"; exit 1; }
made=0; kept=0
while read -r branch; do
  if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then echo "exists   $branch"; kept=$((kept+1)); continue; fi
  if [ "${DRY:-0}" = "1" ]; then echo "would create $branch"; else git push -q origin "refs/remotes/origin/$base:refs/heads/$branch" 2>/dev/null; echo "created  $branch"; fi
  made=$((made+1))
done < <({ grep -v '^#' "$manifest" | cut -f2; echo fix/red-team-findings; } | awk 'NF && !s[$0]++')
echo "OK: created $made, already existed $kept."
