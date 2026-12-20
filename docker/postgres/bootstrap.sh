#!/usr/bin/env bash
# Bootstrap of the three databases and five roles (contract section 1, Architecture-v1 section 10.1,
# lead rulings R-05 and R-10). Idempotent. Runs as a PostgreSQL superuser.
#
# Environment: PGHOST/PGPORT/PGUSER/PGPASSWORD (superuser connection; PGHOST may be a socket dir)
#   TBP_UPSTREAM_DB_PASSWORD TBP_RAIL_DB_PASSWORD TBP_EXECUTOR_DB_PASSWORD
#   TBP_EVAL_DB_PASSWORD TBP_OBS_DB_PASSWORD
set -euo pipefail

for v in TBP_UPSTREAM_DB_PASSWORD TBP_RAIL_DB_PASSWORD TBP_EXECUTOR_DB_PASSWORD TBP_EVAL_DB_PASSWORD TBP_OBS_DB_PASSWORD; do
  if [ -z "${!v:-}" ]; then echo "bootstrap: $v is not set" >&2; exit 2; fi
done

run() { psql -X -v ON_ERROR_STOP=1 -q "$@"; }

run -d postgres \
  -v up_pw="$TBP_UPSTREAM_DB_PASSWORD" -v rail_pw="$TBP_RAIL_DB_PASSWORD" \
  -v exec_pw="$TBP_EXECUTOR_DB_PASSWORD" -v eval_pw="$TBP_EVAL_DB_PASSWORD" -v obs_pw="$TBP_OBS_DB_PASSWORD" <<'SQL'
-- roles (created without privileges, passwords always resynced)
SELECT format('CREATE ROLE %I LOGIN', r) FROM (VALUES ('tbp_upstream'), ('tbp_rail'), ('tbp_executor'),
  ('tbp_eval_ro'), ('tbp_obs_ro')) AS t(r)
  WHERE NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = r) \gexec
ALTER ROLE tbp_upstream PASSWORD :'up_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER ROLE tbp_rail     PASSWORD :'rail_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER ROLE tbp_executor PASSWORD :'exec_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER ROLE tbp_eval_ro  PASSWORD :'eval_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER ROLE tbp_obs_ro   PASSWORD :'obs_pw' NOSUPERUSER NOCREATEDB NOCREATEROLE;
ALTER ROLE tbp_eval_ro SET default_transaction_read_only = on;
ALTER ROLE tbp_obs_ro  SET default_transaction_read_only = on;

-- databases, each owned by its service role
SELECT format('CREATE DATABASE %I OWNER %I', d, o) FROM (VALUES ('upstream_db', 'tbp_upstream'),
  ('rail_db', 'tbp_rail'), ('executor_db', 'tbp_executor')) AS t(d, o)
  WHERE NOT EXISTS (SELECT 1 FROM pg_database WHERE datname = d) \gexec

-- no database is reachable or writable through PUBLIC (R-05: TEMPORARY revoked on each)
REVOKE ALL ON DATABASE upstream_db, rail_db, executor_db FROM PUBLIC;
REVOKE TEMPORARY ON DATABASE upstream_db, rail_db, executor_db FROM PUBLIC;
REVOKE CONNECT ON DATABASE postgres, template1 FROM PUBLIC;
REVOKE TEMPORARY ON DATABASE postgres, template1 FROM PUBLIC;

-- the evaluator reads the evidence of all three databases; the observer connects to executor_db (lock
-- state) and rail_db (R-10: rail evidence views only, granted below) and never to upstream_db
GRANT CONNECT ON DATABASE upstream_db, rail_db, executor_db TO tbp_eval_ro;
GRANT CONNECT ON DATABASE executor_db, rail_db TO tbp_obs_ro;
SQL

# per database: schema public closed to PUBLIC, schema evidence open to tbp_eval_ro (SELECT only)
for pair in "upstream_db:tbp_upstream" "rail_db:tbp_rail" "executor_db:tbp_executor"; do
  db="${pair%%:*}"; owner="${pair##*:}"
  run -d "$db" -v owner="$owner" <<'SQL'
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SELECT format('CREATE SCHEMA IF NOT EXISTS evidence AUTHORIZATION %I', :'owner') \gexec
REVOKE ALL ON SCHEMA evidence FROM PUBLIC;
GRANT USAGE ON SCHEMA evidence TO tbp_eval_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO tbp_eval_ro;
SELECT format('ALTER DEFAULT PRIVILEGES FOR ROLE %I IN SCHEMA evidence GRANT SELECT ON TABLES TO tbp_eval_ro', :'owner') \gexec
SQL
done
# R-10 (finding F-03): the scenario driver reads the receipt of a rail debit as tbp_obs_ro, from schema
# evidence in rail_db only. Read only, no access to schema public, nothing in upstream_db. The rail creates the
# evidence views at startup, after this script, so the grant is by default privileges (objects that tbp_rail
# creates in schema evidence later) plus the existing relations. selftest.sh asserts the exact visible set.
run -d rail_db <<'SQL'
GRANT USAGE ON SCHEMA evidence TO tbp_obs_ro;
GRANT SELECT ON ALL TABLES IN SCHEMA evidence TO tbp_obs_ro;
ALTER DEFAULT PRIVILEGES FOR ROLE tbp_rail IN SCHEMA evidence GRANT SELECT ON TABLES TO tbp_obs_ro;
SQL
echo "bootstrap: ok"
