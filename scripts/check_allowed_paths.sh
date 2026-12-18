#!/usr/bin/env bash
# Usage: scripts/check_allowed_paths.sh <T1|T2|T3|T4|T5|T10|T11|T12|lead> [task number, required for lead]
# Run after unzipping an agent's output onto a clean task branch.
# Fails if any changed or new file is outside the task's allowed paths
# (Roadmap section 5 allowed-path lines; Architecture 13.2) or has CRLF line endings.
set -euo pipefail

task="${1:-}"
tasknum="${2:-}"
case "$task" in
  T1) allowed=("src/tbp/rail/" "tests/rail/" "handoff/T1.md" "handoff/tasks/") ;;
  T2) allowed=("src/tbp/upstream/" "tests/upstream/" "handoff/T2.md" "handoff/tasks/") ;;
  T3) allowed=("src/tbp/evaluator/" "tests/evaluator/" "handoff/T3.md" "handoff/tasks/") ;;
  T4) allowed=("src/tbp/executor/" "tests/executor/" "handoff/T4.md" "handoff/tasks/") ;;
  T5) allowed=("src/tbp/adversary/" "tests/adversary/" "handoff/T5.md" "handoff/tasks/") ;;
  T10) allowed=("tests/oracle/" "handoff/T10.md" "handoff/tasks/") ;;
  T11) allowed=("tests/redteam/evidence/" "handoff/T11.md" "handoff/tasks/") ;;
  T12) allowed=("tests/redteam/api/" "handoff/T12.md" "handoff/tasks/") ;;
  lead)
    # lead tasks: read the allowed paths from the task file itself (red-team finding: the lead lane was unchecked)
    if [ -z "$tasknum" ]; then echo "usage: $0 lead <task number>" >&2; exit 2; fi
    tf="$(git rev-parse --show-toplevel)/docs/plan/tasks/task_${tasknum}.md"
    [ -f "$tf" ] || { echo "FAIL: $tf not found" >&2; exit 2; }
    mapfile -t allowed < <(grep -m1 '^Allowed paths:' "$tf" | grep -o '`[^`]*`' | tr -d '`' | sed 's#\*\*$##' | grep -E '[/.]|^(Makefile|LICENSE)$') ;;
  T8) allowed=("handoff/tasks/") ;;
  T0|T6|T7|T9)
    echo "SKIP: $task is lead-run or read-only; no component path check."
    exit 0 ;;
  *)
    echo "usage: $0 <T1|T2|T3|T4|T5|T10|T11|T12|lead> [task number]" >&2
    exit 2 ;;
esac

cd "$(git rev-parse --show-toplevel)"

mapfile -t changed < <({ git diff --name-only HEAD; git ls-files --others --exclude-standard; } | sort -u)

if [ "${#changed[@]}" -eq 0 ]; then
  echo "FAIL: no changed files found."
  exit 1
fi

bad=0
for f in "${changed[@]}"; do
  ok=0
  for a in "${allowed[@]}"; do
    case "$a" in
      */) [[ "$f" == "$a"* ]] && ok=1 ;;
      *)  [[ "$f" == "$a" ]] && ok=1 ;;
    esac
  done
  if [ "$ok" -eq 0 ]; then
    echo "OUTSIDE ALLOWED PATHS: $f"
    bad=1
  elif [ -f "$f" ] && grep -lI $'\r' -- "$f" >/dev/null 2>&1; then
    echo "CRLF LINE ENDINGS: $f"
    bad=1
  fi
done

if [ "$bad" -ne 0 ]; then
  echo "FAIL: $task output violates ownership or line-ending rules."
  exit 1
fi
echo "PASS: ${#changed[@]} file(s), all inside $task allowed paths, LF only."
