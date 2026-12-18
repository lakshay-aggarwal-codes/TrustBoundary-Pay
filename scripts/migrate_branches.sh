#!/usr/bin/env bash
# One-time cleanup after switching from one-branch-per-task to area branches.
# For every old branch listed in column 10 of docs/plan/branches.tsv that exists on GitHub:
#   - no commits beyond integration: deleted;
#   - exactly one commit beyond integration: that commit is re-applied onto its new area branch with the new
#     subject and trailer, then the old branch is deleted;
#   - anything else: left alone and reported.
# Usage: bash scripts/migrate_branches.sh      (DRY=1 to preview)     Env: TBP_REPO, BASE (default integration)
set -euo pipefail
repo="${TBP_REPO:-/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay}"; base="${BASE:-integration}"
cd "$repo"
[ -z "$(git status --porcelain)" ] || { echo "STOP: working tree not clean"; exit 1; }
git fetch -q origin --prune
git switch -q "$base"; git merge -q --ff-only "origin/$base"
dry="${DRY:-0}"; del=0; moved=0; left=0
while IFS=$'\t' read -r n branch code type rnd agent prio msg needs old; do
  case "$n" in \#*|"") continue ;; esac
  [ -n "$old" ] || continue
  git ls-remote --exit-code --heads origin "$old" >/dev/null 2>&1 || continue
  ahead="$(git rev-list --count "origin/$base..origin/$old")"
  if [ "$ahead" = "0" ]; then
    if [ "$dry" = "1" ]; then echo "would delete empty $old"; else git push -q origin --delete "$old"; echo "deleted  $old"; fi
    del=$((del+1))
  elif [ "$ahead" = "1" ]; then
    scope="${branch#*/}"; sha="$(git rev-parse "origin/$old")"
    if [ "$dry" = "1" ]; then echo "would move $old ($sha) onto $branch, then delete it"; moved=$((moved+1)); continue; fi
    if git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1; then git switch -q -C "$branch" "origin/$branch"; else git switch -q -C "$branch" "$base"; fi
    if [ "$(git rev-list --count "origin/$base..$branch" 2>/dev/null || echo 0)" != "0" ]; then echo "SKIP $old: $branch already holds unmerged commits"; git switch -q "$base"; left=$((left+1)); continue; fi
    git reset -q --hard "origin/$base"
    git cherry-pick -n "$sha" >/dev/null
    git commit -q -m "${type}(${scope}): ${msg,}" -m "Task: ${n}"
    git push -q -u origin "$branch"; git push -q origin --delete "$old"
    git switch -q "$base"; git branch -q -D "$old" 2>/dev/null || true
    echo "moved    $old -> $branch"; moved=$((moved+1))
  else
    echo "LEFT     $old has $ahead commits beyond $base; handle it by hand"; left=$((left+1))
  fi
done < docs/plan/branches.tsv
echo "OK: deleted $del empty, moved $moved, left $left."
