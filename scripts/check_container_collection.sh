#!/usr/bin/env bash
# Task 89: collect one run's evidence from the evaluator's own container, and check that no other service
# holds the tbp_eval_ro credential. Needs Docker. It RESETS the stack's databases (one scenario run).
# The agent has no container of its own: it runs inside `tools`, so the `tools` check covers it.
# The `postgres` container holds every role password by design and is not checked.
set -euo pipefail
cd "$(git rev-parse --show-toplevel)"
sha="$(git rev-parse --short HEAD)"
read -r -a COMPOSE <<<"${COMPOSE:-docker compose}"

fail() { echo "CONTAINER COLLECTION FAIL: $*"; exit 1; }
[ -f .env ] || fail "no .env (run make env)"

"${COMPOSE[@]}" up -d --build --wait

# Fails if the environment it runs in holds the evaluator password or the superuser password.
absent='import os,sys
bad=[k for k in ("TBP_EVAL_DB_PASSWORD","TBP_PG_PASSWORD","PGPASSWORD") if os.environ.get(k)]
print("present:", bad or "none")
sys.exit(1 if bad else 0)'
for svc in upstream rail executor; do
  echo -n "$svc "; "${COMPOSE[@]}" exec -T "$svc" python -c "$absent" || fail "$svc holds a forbidden credential"
done
echo -n "tools "; "${COMPOSE[@]}" run --rm -T --no-deps tools python -c "$absent" || fail "tools holds a forbidden credential"

"${COMPOSE[@]}" run --rm -T --no-deps tools python -c 'import psycopg,sys
try:
    psycopg.connect(host="postgres", user="tbp_eval_ro", dbname="executor_db", connect_timeout=5).close()
except psycopg.OperationalError:
    print("tools cannot log in as tbp_eval_ro")
    sys.exit(0)
sys.exit(1)' || fail "tools logged in as tbp_eval_ro without a password"

"${COMPOSE[@]}" run --rm -T --no-deps evaluator python -c 'import os,sys
keys=sorted(k for k in os.environ if k.endswith(("_PASSWORD","_TOKEN")))
print("evaluator holds:", keys)
sys.exit(0 if keys==["TBP_EVAL_DB_PASSWORD"] else 1)' || fail "evaluator holds other secrets or lacks its own"

# One run from the driver container (no --collect there), then collection from the evaluator container.
rel="artifacts/container-check/$(date -u +%Y%m%dT%H%M%SZ)"
mkdir -p "$rel"
chmod 777 artifacts/container-check "$rel"  # the containers write as uid 10001
"${COMPOSE[@]}" run --rm -T -v "$PWD/08_RC4_REGISTRIES.md:/app/registry.md:ro" -e TBP_REGISTRY_PATH=/app/registry.md \
  tools python -m tbp.adversary run-all --scenario BEN-01 --cell U0xR1 --seeds 1 --runs-dir "$rel" \
  || fail "the scenario run failed in the tools container"
run_json="$(find "$rel" -name run.json | head -n 1)"
[ -n "$run_json" ] || fail "no run.json was written"
run_dir="$(dirname "$run_json")"
chmod 777 "$run_dir"
[ ! -e "$run_dir/bundle.json" ] || fail "a bundle exists before the evaluator ran"
"${COMPOSE[@]}" run --rm -T --no-deps evaluator python -m tbp.evaluator collect --run-dir "/app/$run_dir" \
  || fail "collection failed in the evaluator container"
[ -s "$run_dir/bundle.json" ] || fail "no bundle.json"
python3 - "$run_dir/bundle.json" <<'PY' || fail "the bundle holds no attempt or no journal row"
import json, sys
text = open(sys.argv[1], encoding="utf-8").read()
data = json.loads(text)
rows = {k: len(v) for k, v in data.items() if isinstance(v, list)}
rows.update({f"{k}.{n}": len(v) for k, d in data.items() if isinstance(d, dict) for n, v in d.items() if isinstance(v, list)})
print("bundle rows:", {k: v for k, v in rows.items() if v})
sys.exit(0 if any("attempt" in k and v for k, v in rows.items()) and any("journal" in k and v for k, v in rows.items()) else 1)
PY
echo "CONTAINER COLLECTION PASS sha=$sha run=$run_dir"
