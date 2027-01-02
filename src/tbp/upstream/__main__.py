"""``python -m tbp.upstream``: run the service on port 8001 (docker/entrypoint.sh picks this up)."""

from __future__ import annotations

import os

import uvicorn

from .app import create_app


def main() -> None:
    uvicorn.run(
        create_app(),
        host=os.environ.get("TBP_UPSTREAM_BIND", "127.0.0.1"),
        port=int(os.environ.get("TBP_UPSTREAM_PORT", "8001")),
    )


if __name__ == "__main__":
    main()
