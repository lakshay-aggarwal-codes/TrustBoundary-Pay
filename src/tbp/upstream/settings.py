"""Service settings: the two bearer tokens the upstream service checks (contract section 0)."""

from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    admin_token: str
    executor_token: str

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
        )
