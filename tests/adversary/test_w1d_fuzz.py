"""W1-D: a fuzz run the evaluator cannot decide is INCONCLUSIVE, never PASS."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from tbp.adversary import fuzz


@pytest.mark.parametrize(("oracle", "expected"), [([], "INCONCLUSIVE"), (["obl_FUZZ-A: 2 debits"], "FAIL")])
def test_an_inconclusive_verdict_is_its_own_status(tmp_path: Path, oracle: list[str], expected: str) -> None:
    finding = {"code": "INCONCLUSIVE_ORDERING", "severity": "INFO"}
    verdict = {"findings": [finding], "quiescent": True}
    bundle: dict[str, Any] = {"executor": {"attempts": [], "attempt_events": []}, "upstream": {}}
    (tmp_path / "verdict.json").write_text(json.dumps(verdict))
    (tmp_path / "bundle.json").write_text(json.dumps(bundle))
    record: dict[str, Any] = {"oracle": oracle}
    fuzz.judge_record(record, tmp_path)
    assert record["status"] == expected
