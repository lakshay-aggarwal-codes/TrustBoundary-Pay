#!/usr/bin/env bash
# Clean-clone reproduction check (gate C8).
# Usage: bash docs/reproduce_clean_clone.sh <repo-url-or-path> [ref] [workdir]
# Default ref: integration. Default STACK=0 runs only the checks that need no Docker.
# STACK=1 also runs make env, make up, make smoke and make down (needs Docker and the compose plugin).
set -euo pipefail
src="${1:?usage: reproduce_clean_clone.sh <repo-url-or-path> [ref] [workdir]}"
ref="${2:-integration}"
work="${3:-$(mktemp -d)}"
stack="${STACK:-0}"

echo "== clone $src at $ref into $work/tbp"
git clone --quiet "$src" "$work/tbp"
cd "$work/tbp"
git checkout --quiet "$ref"
echo "commit: $(git rev-parse HEAD)"
echo "tracked-tree status (expect empty):"
git status --porcelain

echo "== venv and install"
python3 -m venv .venv
.venv/bin/pip install -q -e ".[dev]"

echo "== frozen contract hash"
grep -E '  contracts/CONTRACT.md$' SHA256_CONTRACT_V1.txt | sha256sum -c -
bash verify_contract_v1_freeze.sh | tail -3

echo "== lint and tests (no stack)"
make lint
make test-contract
make test C=evaluator
make test C=adversary
echo "pass counts (the make targets run with -q -q and print no totals):"
for c in contract evaluator adversary; do
  echo "$c: $(.venv/bin/python -m pytest tests/$c -q -p no:cacheprovider -o addopts= 2>&1 | tail -1)"
done

echo "== campaign dry run of the recorded scope (no service contacted)"
mkdir -p artifacts/dry
.venv/bin/python scripts/campaign.py --dry-run --list-file docs/campaign/reduced_scope.txt --seeds 1 \
  --campaign-id clean-clone-dry --runs-dir artifacts/dry/runs --out artifacts/dry/out > artifacts/dry.json || true
.venv/bin/python - <<'PY'
import json
c = json.load(open("artifacts/dry.json"))["counts"]
got = {k: (v["planned"], v["not_selected"]) for k, v in c.items()}
want = {"scenario": (215, 64), "crash": (2, 43), "mutant": (18, 0)}
print("planned, not selected:", got)
assert got == want, f"plan differs from the recorded campaign: {want}"
print("dry-run plan equals the recorded campaign plan")
PY

if [ "$stack" = "1" ]; then
  echo "== stack: make env, make up, make smoke"
  make env
  make up
  make smoke
  make down
else
  echo "== stack steps skipped (STACK=0): make env, make up, make smoke, make down are UNVERIFIED in this run"
fi
echo "== done: $work/tbp"
