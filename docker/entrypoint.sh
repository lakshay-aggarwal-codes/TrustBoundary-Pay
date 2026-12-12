#!/bin/sh
# Service launcher. ``entrypoint.sh <service> <port>`` runs ``python -m tbp.<service>`` when the
# package exists in the image, otherwise the health-only stub. Anything else is executed as a command
# (so ``docker compose run --rm tools python -m tbp.adversary ...`` works).
set -eu
case "${1:-}" in
  upstream | rail | executor)
    svc="$1"
    port="${2:?port required}"
    if python -c "
import importlib.util, sys
try:
    sys.exit(0 if importlib.util.find_spec('tbp.${svc}.__main__') else 1)
except ModuleNotFoundError:
    sys.exit(1)
" 2>/dev/null; then
      echo "entrypoint: starting tbp.${svc} on ${port}" >&2
      exec python -m "tbp.${svc}"
    fi
    echo "entrypoint: tbp.${svc} not present, starting the T0 stub on ${port}" >&2
    exec python /app/docker/stub_service.py "$svc" "$port"
    ;;
  stub)
    exec python /app/docker/stub_service.py stub "${2:-8000}"
    ;;
  *)
    exec "$@"
    ;;
esac
