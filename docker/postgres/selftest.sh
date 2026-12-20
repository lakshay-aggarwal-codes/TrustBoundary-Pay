#!/usr/bin/env bash
# Bootstrap self-test (lead rulings R-05 and R-10). Needs the superuser connection of bootstrap.sh in PGHOST,
# PGPORT, PGUSER, PGPASSWORD and the five TBP_*_DB_PASSWORD variables. Prints PASS/FAIL lines and
# exits non-zero on any FAIL. It attempts forbidden statements and, for one positive control, creates and
# drops the view evidence.v_selftest in executor_db and evidence.v_selftest_rail in rail_db; it leaves no
# other change.
set -uo pipefail

fail=0
pass() { echo "PASS $1"; }
bad() { echo "FAIL $1"; fail=1; }

# as_role ROLE PASSWORD DB SQL -> prints psql output, returns psql status
as_role() {
  local role="$1" pw="$2" db="$3" sql="$4"
  PGUSER="$role" PGPASSWORD="$pw" PGCONNECT_TIMEOUT=5 psql -X -v ON_ERROR_STOP=1 -q -At -d "$db" -c "$sql" 2>&1
}

expect_fail() { # name role pw db sql pattern
  local name="$1" out
  out="$(as_role "$2" "$3" "$4" "$5")" && { bad "$name (statement succeeded)"; return; }
  if echo "$out" | grep -qi -- "$6"; then pass "$name"; else bad "$name (wrong error: $(echo "$out" | head -1))"; fi
}

expect_ok() { # name role pw db sql
  local out
  out="$(as_role "$2" "$3" "$4" "$5")" && pass "$1" || bad "$1 ($(echo "$out" | head -1))"
}

declare -A PW=([tbp_eval_ro]="$TBP_EVAL_DB_PASSWORD" [tbp_obs_ro]="$TBP_OBS_DB_PASSWORD"
  [tbp_upstream]="$TBP_UPSTREAM_DB_PASSWORD" [tbp_rail]="$TBP_RAIL_DB_PASSWORD" [tbp_executor]="$TBP_EXECUTOR_DB_PASSWORD")

# R-05: each read-only role, in a transaction switched to READ WRITE, cannot create a temp table
# (checked in every database the role may connect to).
for pair in "tbp_eval_ro:upstream_db" "tbp_eval_ro:rail_db" "tbp_eval_ro:executor_db" "tbp_obs_ro:executor_db" "tbp_obs_ro:rail_db"; do
  role="${pair%%:*}"; db="${pair##*:}"
  expect_fail "R-05 $role $db: SET TRANSACTION READ WRITE then CREATE TEMP TABLE fails" "$role" "${PW[$role]}" "$db" \
    "BEGIN; SET TRANSACTION READ WRITE; CREATE TEMP TABLE t_tbp_selftest(x int); COMMIT;" "permission denied to create temporary tables"
done

# R-05: PUBLIC cannot connect to postgres or template1
for role in tbp_eval_ro tbp_obs_ro tbp_upstream tbp_rail tbp_executor; do
  for db in postgres template1; do
    expect_fail "R-05 $role cannot connect to $db" "$role" "${PW[$role]}" "$db" "SELECT 1" "permission denied for database"
  done
done

# Read-only roles are read-only by default and cannot write even if the session is changed.
expect_fail "tbp_eval_ro default transaction is read-only" tbp_eval_ro "${PW[tbp_eval_ro]}" upstream_db \
  "CREATE TABLE evidence.x_selftest(x int)" "read-only transaction\|permission denied"
expect_fail "tbp_eval_ro cannot create in public" tbp_eval_ro "${PW[tbp_eval_ro]}" rail_db \
  "BEGIN; SET TRANSACTION READ WRITE; CREATE TABLE public.x_selftest(x int); COMMIT;" "permission denied"

# Isolation between the service roles and the observer.
expect_fail "tbp_obs_ro cannot connect to upstream_db" tbp_obs_ro "${PW[tbp_obs_ro]}" upstream_db "SELECT 1" "permission denied for database"
expect_fail "tbp_upstream cannot connect to rail_db" tbp_upstream "${PW[tbp_upstream]}" rail_db "SELECT 1" "permission denied for database"
expect_fail "tbp_rail cannot connect to executor_db" tbp_rail "${PW[tbp_rail]}" executor_db "SELECT 1" "permission denied for database"
expect_fail "tbp_executor cannot connect to upstream_db" tbp_executor "${PW[tbp_executor]}" upstream_db "SELECT 1" "permission denied for database"

# Positive controls: the grants that must exist do exist.
expect_ok "tbp_obs_ro connects to executor_db and reads pg_locks" tbp_obs_ro "${PW[tbp_obs_ro]}" executor_db "SELECT count(*) FROM pg_locks"
expect_ok "tbp_eval_ro reads schema evidence (create view by owner, select by evaluator)" tbp_executor "${PW[tbp_executor]}" executor_db \
  "CREATE OR REPLACE VIEW evidence.v_selftest AS SELECT 1 AS one"
expect_ok "tbp_eval_ro selects the new evidence view (default privileges)" tbp_eval_ro "${PW[tbp_eval_ro]}" executor_db "SELECT one FROM evidence.v_selftest"
expect_fail "tbp_obs_ro cannot read schema evidence" tbp_obs_ro "${PW[tbp_obs_ro]}" executor_db "SELECT one FROM evidence.v_selftest" "permission denied"
as_role tbp_executor "${PW[tbp_executor]}" executor_db "DROP VIEW IF EXISTS evidence.v_selftest" >/dev/null
# R-10: tbp_obs_ro reads the rail evidence views (schema evidence in rail_db) and nothing else there.
expect_ok "R-10 tbp_obs_ro connects to rail_db" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db "SELECT 1"
expect_ok "R-10 tbp_rail creates the control view evidence.v_selftest_rail" tbp_rail "${PW[tbp_rail]}" rail_db \
  "CREATE OR REPLACE VIEW evidence.v_selftest_rail AS SELECT 1 AS one"
expect_ok "R-10 tbp_obs_ro selects a rail evidence view (default privileges)" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db \
  "SELECT one FROM evidence.v_selftest_rail"
if [ "$(as_role tbp_rail "${PW[tbp_rail]}" rail_db "SELECT to_regclass('evidence.v_debit_journal') IS NOT NULL")" = "t" ]; then
  expect_ok "R-10 tbp_obs_ro selects evidence.v_debit_journal" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db \
    "SELECT count(*) FROM evidence.v_debit_journal"
  expect_ok "R-10 tbp_obs_ro selects evidence.v_payment_refs" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db \
    "SELECT count(*) FROM evidence.v_payment_refs"
else
  echo "SKIP R-10 the rail has not created its evidence views yet (the v_selftest_rail line covers the grant)"
fi
expect_fail "R-10 tbp_obs_ro cannot select public.journal" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db \
  "SELECT count(*) FROM public.journal" "permission denied"
expect_fail "R-10 tbp_obs_ro cannot select public.ref_outcomes" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db \
  "SELECT count(*) FROM public.ref_outcomes" "permission denied"
expect_fail "R-10 tbp_obs_ro cannot write in schema evidence" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db \
  "BEGIN; SET TRANSACTION READ WRITE; CREATE TABLE evidence.x_obs_selftest(x int); COMMIT;" "permission denied"
expect_fail "R-10 tbp_obs_ro cannot create in public" tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db \
  "BEGIN; SET TRANSACTION READ WRITE; CREATE TABLE public.x_obs_selftest(x int); COMMIT;" "permission denied"
# the relations tbp_obs_ro can SELECT in rail_db (system schemas aside) are exactly the rail evidence views
visible="$(as_role tbp_obs_ro "${PW[tbp_obs_ro]}" rail_db "SELECT count(*) FROM pg_class c JOIN pg_namespace n ON n.oid = c.relnamespace WHERE c.relkind IN ('r','v','m','p','f') AND n.nspname NOT IN ('information_schema') AND n.nspname !~ '^pg_' AND has_table_privilege(c.oid, 'SELECT') AND (n.nspname, c.relname) NOT IN (('evidence','v_debit_journal'),('evidence','v_payment_refs'),('evidence','v_selftest_rail'))")"
if [ "$visible" = "0" ]; then pass "R-10 tbp_obs_ro sees no relation in rail_db outside the evidence views"; else bad "R-10 tbp_obs_ro sees no relation in rail_db outside the evidence views (got: $visible)"; fi
as_role tbp_rail "${PW[tbp_rail]}" rail_db "DROP VIEW IF EXISTS evidence.v_selftest_rail" >/dev/null
expect_ok "tbp_executor owns executor_db and can create a temp table" tbp_executor "${PW[tbp_executor]}" executor_db "CREATE TEMP TABLE t_own(x int)"

if [ "$fail" -eq 0 ]; then echo "selftest: ALL PASS"; else echo "selftest: FAILED"; fi
exit "$fail"
