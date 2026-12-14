"""Compatibility shim: the CLI lives in ``tbp.adversary.__main__`` (use ``python -m tbp.adversary``).

Kept so older callers and tests that load this file keep working. It re-exports the public names only.
"""

from __future__ import annotations

import sys

from tbp.adversary.__main__ import build_registry, main, parse_cell, read_scenarios_file, run_all, select

__all__ = ["build_registry", "main", "parse_cell", "read_scenarios_file", "run_all", "select"]

if __name__ == "__main__":
    sys.exit(main())
