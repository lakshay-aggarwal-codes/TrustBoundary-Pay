#!/usr/bin/env bash
# Clean-clone reproduction check (gate C8).
# Usage: bash docs/reproduce_clean_clone.sh <repo-url-or-path> [ref] [workdir]
# Default ref: integration. Default STACK=0 runs only the checks that need no Docker.
# STACK=1 also runs make env, make up, make smoke and make down (needs Docker and the compose plugin),
# under compose project tbp_cc with its own volume. It never touches project tbp or its volume.
set -euo pipefail
src="${1:?usage: reproduce_clean_clone.sh <repo-url-or-path> [ref] [workdir]}"
ref="${2:-integration}"
work="${3:-$(mktemp -d)}"
stack="${STACK:-0}"

# docker-compose.yml fixes `name: tbp`, so without this the clone would reuse the main stack's volume.
# Not overridable on purpose: this script removes the volume of this project.
project=tbp_cc
volume="${project}_tbp_pgdata"
export COMPOSE="docker compose -p $project"
export COMPOSE_PROJECT_NAME="$project"
stack_started=0

die() {
  echo "ERROR: $*" >&2
  exit 1
}

remove_volume() {
  if docker volume inspect "$volume" >/dev/null 2>&1; then
    docker volume rm "$volume" >/dev/null || return 1
    echo "removed volume $volume"
  fi
}

cleanup() {
  rc=$?
  trap - EXIT
  if [ "$stack_started" = 1 ]; then
    if [ "$rc" != 0 ]; then
      echo "== failed (exit $rc): last log lines of compose project $project"
      $COMPOSE logs --no-color --tail 30 || true
    fi
    echo "== cleanup of compose project $project"
    if make down; then
      remove_volume || rc=1
    else
      echo "ERROR: make down failed for compose project $project" >&2
      rc=1
    fi
  fi
  exit "$rc"
}
trap cleanup EXIT

port_in_use() {
  (exec 3<>"/dev/tcp/127.0.0.1/$1") 2>/dev/null || [ -n "$(docker ps -q --filter "publish=$1")" ]
}

echo "== clone $src at $ref into $work/tbp"
git clone --quiet "$src" "$work/tbp"
cd "$work/tbp"
git checkout --quiet "$ref"
echo "commit: $(git rev-parse HEAD)"
echo "tracked-tree status (expect empty):"
git status --porcelain

if [ "$stack" = "1" ]; then
  echo "== stack preflight (compose project: $project, volume: $volume)"
  docker info >/dev/null 2>&1 || die "Docker is not reachable from this shell"
  db_port="$(sed -n 's/^TBP_PG_PORT=//p' .env.example)"
  [ -n "$db_port" ] || die "TBP_PG_PORT not found in .env.example"
  busy=""
  for port in 8001 8002 8003 "$db_port"; do
    if port_in_use "$port"; then busy="$busy $port"; fi
  done
  [ -z "$busy" ] || die "port(s) in use:$busy. Stop the stack holding them (docker compose down, without -v) and rerun"
  echo "ports free: 8001 8002 8003 $db_port"
fi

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
  echo "== stack: make env, make up, make smoke (compose project: $project)"
  make env
  stack_started=1
  # a volume left by an earlier run holds that run's passwords; start from an empty one
  make down
  remove_volume
  make up
  make smoke
else
  echo "== stack steps skipped (STACK=0): make env, make up, make smoke, make down are UNVERIFIED in this run"
fi
echo "== done: $work/tbp"
