"""``python -m tbp.executor``: run the executor (docker/entrypoint.sh starts this module when present)."""

from __future__ import annotations

import os

import uvicorn

from tbp.executor.app import create_app


def main() -> None:
    uvicorn.run(
        create_app(start_worker=True),
        host=os.environ.get("TBP_EXECUTOR_BIND", "127.0.0.1"),
        port=int(os.environ.get("TBP_EXECUTOR_PORT", "8003")),
        log_level="info",
    )


if __name__ == "__main__":
    main()
