#!/usr/bin/env bash
# Usage: scripts/check_allowed_paths.sh <T1|T2|T3|T4|T5|lead> 
# Run after unzipping an agent's output onto a clean task branch.
# Fails if any changed or new file is outside the task's allowed paths
# (Roadmap section 5 allowed-path lines; Architecture 13.2) or has CRLF line endings.
set -euo pipefail

task="${1:-}"
case "$task" in
  T1) allowed=("src/tbp/rail/" "tests/rail/" "handoff/T1.md") ;;
  T2) allowed=("src/tbp/upstream/" "tests/upstream/" "handoff/T2.md") ;;
  T3) allowed=("src/tbp/evaluator/" "tests/evaluator/" "handoff/T3.md") ;;
  T4) allowed=("src/tbp/executor/" "tests/executor/" "handoff/T4.md") ;;
  T5) allowed=("src/tbp/adversary/" "tests/adversary/" "handoff/T5.md") ;;
  T0|T6|T7|T8|T9|lead)
    echo "SKIP: $task is lead-run or read-only; no component path check."
    exit 0 ;;
  *)
    echo "usage: $0 <T1|T2|T3|T4|T5|lead>" >&2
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
