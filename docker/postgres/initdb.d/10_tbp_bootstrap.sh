#!/usr/bin/env bash
# Runs once on an empty data directory (postgres image docker-entrypoint-initdb.d), over the local socket.
set -euo pipefail
export PGUSER="${POSTGRES_USER:-postgres}"
export PGHOST=/var/run/postgresql
bash /opt/tbp/bootstrap.sh
