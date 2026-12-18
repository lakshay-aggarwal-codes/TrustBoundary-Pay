#!/usr/bin/env bash
# After you ACCEPT a task: rebase its branch on the latest integration, fast-forward integration, push.
# Usage: bash scripts/merge_task.sh NN ["quick test command"]     Env: TBP_REPO, BASE (default integration)
set -euo pipefail
nn="${1:?task number}"; testcmd="${2:-}"
repo="${TBP_REPO:-/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay}"; base="${BASE:-integration}"
cd "$repo"
[ -z "$(git status --porcelain)" ] || { echo "STOP: working tree not clean"; exit 1; }
git fetch -q origin
branch="$(git branch --list "task/${nn}-*" --format='%(refname:short)' | head -1)"
[ -n "$branch" ] || { echo "STOP: no local branch task/${nn}-*"; exit 1; }
git switch -q "$base"; git merge -q --ff-only "origin/$base"
git switch -q "$branch"
if ! git rebase -q "$base"; then echo "STOP: rebase conflict. Resolve it, or ask the agent to redo the task on the new integration."; git rebase --abort || true; git switch -q "$base"; exit 1; fi
if [ -n "$testcmd" ]; then echo "== running: $testcmd"; bash -c "$testcmd"; fi
git push -q --force-with-lease origin "$branch"
git switch -q "$base"; git merge -q --ff-only "$branch"; git push -q origin "$base"
git log --oneline -3
echo "OK: task $nn merged into $base."
