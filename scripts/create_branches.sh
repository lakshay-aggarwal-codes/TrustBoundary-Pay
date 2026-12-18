#!/usr/bin/env bash
# Create every task branch on GitHub once, from the current origin/integration (empty pointers, no commits).
# Usage: bash scripts/create_branches.sh            (creates the missing ones)
#        DRY=1 bash scripts/create_branches.sh      (only prints what it would do)
# Reads docs/plan/branches.tsv. Safe to rerun: an existing remote branch is never touched.
set -euo pipefail
repo="${TBP_REPO:-/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay}"; base="${BASE:-integration}"
cd "$repo"
git fetch -q origin
manifest="docs/plan/branches.tsv"
[ -f "$manifest" ] || { echo "STOP: $manifest not found (install the pack on $base first)"; exit 1; }
git cat-file -e "origin/$base:$manifest" 2>/dev/null || { echo "STOP: $manifest is not on origin/$base yet; push the pack first"; exit 1; }
made=0; kept=0
while IFS=$'\t' read -r n branch code ws rnd agent prio msg needs; do
  case "$n" in \#*|"") continue ;; esac
  if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then
    echo "exists   $branch"; kept=$((kept+1)); continue
  fi
  if [ "${DRY:-0}" = "1" ]; then echo "would create $branch"; else
    git push -q origin "refs/remotes/origin/$base:refs/heads/$branch"; echo "created  $branch"
  fi
  made=$((made+1))
done < "$manifest"
echo "OK: created $made, already existed $kept."
