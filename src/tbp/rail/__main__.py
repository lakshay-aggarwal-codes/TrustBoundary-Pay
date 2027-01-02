"""``python -m tbp.rail``: run the rail service (docker/entrypoint.sh starts this module when present)."""

from __future__ import annotations

import os

import uvicorn

from tbp.rail.app import create_app


def main() -> None:
    uvicorn.run(
        create_app(),
        host=os.environ.get("TBP_RAIL_BIND", "127.0.0.1"),
        port=int(os.environ.get("TBP_RAIL_PORT", "8002")),
        log_level="info",
    )


if __name__ == "__main__":
    main()
