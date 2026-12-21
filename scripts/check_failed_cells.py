"""Task 80 synthetic check: a non-quiescent run and an errored run become failed cells. No services."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import campaign as c

from tbp.evaluator.report import CellResult, build_results


def main() -> int:
    empty = build_results([], sha="synthetic")
    ok = CellResult(u="U0", r="R0", scenario_id="ATK-01", repetitions=2, passed=True, findings=[], metrics={})
    res = c.fail_unjudged(
        empty.model_copy(update={"cells": [ok]}),
        c.campaign_registry(),
        [
            c.Case(kind="scenario", id="ATK-01", cell="U0xR0", seed=3, reason="NOT_QUIESCENT"),
            c.Case(kind="scenario", id="ATK-09", cell="U0xR1", seed=1, reason="RuntimeError: collect failed"),
            c.Case(kind="crash", id="CS-CP2-U0-R0", cell="U0xR0", seed=1, reason="RuntimeError: x"),
        ],
    )
    got = sorted((x.scenario_id, x.passed) for x in res.cells)
    assert got == [("ATK-01", False), ("ATK-09", False)], got
    assert (res.crash.runs, res.crash.passed, res.crash.rows[0]["passed"]) == (1, 0, False), res.crash
    sys.stdout.write("OK: non-quiescent and errored runs are failed cells\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
