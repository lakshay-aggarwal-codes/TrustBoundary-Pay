#!/usr/bin/env bash
# Apply one agent's output zip as ONE commit on the task's pre-created branch, under YOUR git identity.
# Usage: bash scripts/apply_task.sh NN CODE "Short message" ["test command"]
#   NN task number, CODE path-check code (T1 T2 T3 T4 T5 T10 T11 T12 T8 lead), message 2 to 6 words.
# The branch name comes from docs/plan/branches.tsv (the single source of truth). The branch was created by
# scripts/create_branches.sh and is empty; it is moved to the newest integration, then gets the one commit.
# Env:   TBP_REPO (default /mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay)
#        DOWNLOADS (default /mnt/c/Users/Lakshay/Downloads)   ZIP (default $DOWNLOADS/tbp-task-NN-out.zip)
#        NOZIP=1 when you wrote the file yourself (reviewer reports); BASE (default integration)
#        FORCE=1 to redo a task whose branch already holds commits (the old commits are replaced)
set -euo pipefail
nn="${1:?task number}"; code="${2:?path-check code}"; msg="${3:?short commit message}"; testcmd="${4:-}"
repo="${TBP_REPO:-/mnt/c/Users/Lakshay/Desktop/TrustBoundary-Pay}"
zip="${ZIP:-${DOWNLOADS:-/mnt/c/Users/Lakshay/Downloads}/tbp-task-${nn}-out.zip}"
base="${BASE:-integration}"
cd "$repo"
[ -z "$(git status --porcelain)" ] || { echo "STOP: working tree not clean:"; git status --porcelain; exit 1; }
name="$(git config user.name || true)"; email="$(git config user.email || true)"
[ -n "$name" ] && [ -n "$email" ] || { echo "STOP: set git user.name and user.email to your own name first"; exit 1; }
if echo "$name $email" | grep -qiE 'claude|anthropic|\bbot\b|noreply@anthropic'; then echo "STOP: git identity looks like a tool: $name <$email>"; exit 1; fi
words=$(echo "$msg" | wc -w)
[ "$words" -ge 2 ] && [ "$words" -le 6 ] || { echo "STOP: message must be 2 to 6 words (got $words): $msg"; exit 1; }
if echo "$msg" | grep -qiE 'claude|anthropic|co-authored|generated|session|ai '; then echo "STOP: message mentions a tool"; exit 1; fi
git fetch -q origin
git switch -q "$base"; git merge -q --ff-only "origin/$base"
branch="$(awk -F'\t' -v n="$nn" '$1==n {print $2; exit}' docs/plan/branches.tsv 2>/dev/null || true)"
if [ -z "$branch" ]; then
  slug="$(echo "$msg" | tr 'A-Z' 'a-z' | tr -cs 'a-z0-9' ' ' | awk '{print $1"-"$2"-"$3}' | sed 's/-*$//')"
  branch="task/${nn}-${slug}"; echo "note: task $nn is not in docs/plan/branches.tsv; using $branch"
fi
remote_has=0; git ls-remote --exit-code --heads origin "$branch" >/dev/null 2>&1 && remote_has=1
if [ "$remote_has" = "1" ]; then
  ahead="$(git rev-list --count "origin/$base..origin/$branch")"
  if [ "$ahead" != "0" ] && [ "${FORCE:-0}" != "1" ]; then
    echo "STOP: origin/$branch already holds $ahead commit(s) beyond $base. Merge it, or rerun with FORCE=1 to replace them."; exit 1
  fi
fi
git switch -q -C "$branch" "$base"
ok=0
cleanup() { if [ "$ok" != "1" ]; then echo "== failed: undoing (the tree was clean before, nothing of yours is touched)"; git reset -q --hard; git clean -fdq; git switch -q "$base"; git branch -q -D "$branch" 2>/dev/null || true; fi; }
trap cleanup EXIT
if [ "${NOZIP:-0}" != "1" ]; then [ -f "$zip" ] || { echo "STOP: $zip not found"; exit 1; }; unzip -q -o "$zip"; fi
if [ "$code" = "lead" ]; then bash scripts/check_allowed_paths.sh lead "$nn"; else bash scripts/check_allowed_paths.sh "$code"; fi
if [ -n "$testcmd" ]; then echo "== running: $testcmd"; bash -c "$testcmd"; fi
git add -A
git commit -q -m "Task ${nn}: ${msg}"
if git log -1 --format=%B | grep -qiE 'claude|anthropic|co-authored|generated with'; then echo "STOP: attribution found in the commit message"; exit 1; fi
echo "author: $(git log -1 --format='%an <%ae>')"
if [ "$remote_has" = "1" ] && [ "${FORCE:-0}" = "1" ]; then git push -q -u --force-with-lease origin "$branch"; else git push -q -u origin "$branch"; fi
ok=1
git log --oneline -3
echo "OK: branch $branch pushed. Next: bash scripts/merge_task.sh $nn"
