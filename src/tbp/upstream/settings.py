"""Service settings: the two bearer tokens the upstream service checks (contract section 0)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    admin_token: str
    executor_token: str
    push_token: str = ""  # UPSTREAM_PUSH_TOKEN: bearer for executor /internal/events
    executor_url: str = "http://localhost:8003"  # TBP_EXECUTOR_URL

    def __post_init__(self) -> None:
        if not self.admin_token or not self.executor_token:
            raise ValueError("UPSTREAM_ADMIN_TOKEN and UPSTREAM_EXECUTOR_TOKEN must be set and non-empty")
        if self.admin_token == self.executor_token:
            raise ValueError("UPSTREAM_ADMIN_TOKEN and UPSTREAM_EXECUTOR_TOKEN must differ")

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            admin_token=os.environ.get("UPSTREAM_ADMIN_TOKEN", ""),
            executor_token=os.environ.get("UPSTREAM_EXECUTOR_TOKEN", ""),
            push_token=os.environ.get("UPSTREAM_PUSH_TOKEN", ""),
            executor_url=os.environ.get("TBP_EXECUTOR_URL", "http://localhost:8003"),
        )
