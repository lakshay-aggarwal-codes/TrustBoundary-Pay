#!/usr/bin/env bash
# After you ACCEPT a task: rebase its branch on the latest integration, fast-forward integration, push.
# Usage: bash scripts/merge_task.sh NN ["quick test command"]     Env: TBP_REPO, BASE (default integration)
# The branch name comes from docs/plan/branches.tsv.
set -euo pipefail
nn="${1:?task number}"; testcmd="${2:-}"
repo="${TBP_REPO:-/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay}"; base="${BASE:-integration}"
cd "$repo"
[ -z "$(git status --porcelain)" ] || { echo "STOP: working tree not clean"; exit 1; }
git fetch -q origin
git switch -q "$base"; git merge -q --ff-only "origin/$base"
branch="$(awk -F'\t' -v n="$nn" '$1==n {print $2; exit}' docs/plan/branches.tsv 2>/dev/null || true)"
[ -n "$branch" ] || branch="$(git branch -r --list "origin/task/${nn}-*" --format='%(refname:short)' | head -1 | sed 's#^origin/##')"
[ -n "$branch" ] || { echo "STOP: no branch known for task $nn"; exit 1; }
git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1 || { echo "STOP: origin/$branch does not exist"; exit 1; }
[ "$(git rev-list --count "origin/$base..origin/$branch")" != "0" ] || { echo "STOP: origin/$branch has no commit yet (apply_task.sh has not run for task $nn)"; exit 1; }
git switch -q -C "$branch" "origin/$branch"
if ! git rebase -q "$base"; then echo "STOP: rebase conflict. Resolve it, or ask the agent to redo the task on the new integration."; git rebase --abort || true; git switch -q "$base"; exit 1; fi
if [ -n "$testcmd" ]; then echo "== running: $testcmd"; bash -c "$testcmd"; fi
git push -q --force-with-lease origin "$branch"
git switch -q "$base"; git merge -q --ff-only "$branch"; git push -q origin "$base"
git log --oneline -3
echo "OK: task $nn merged into $base."
