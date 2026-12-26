"""The bundle loader accepts only identifier-like scenario_id and run_id (F-64-06)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.redteam.evidence.test_injection import HOSTILE

from tbp.evaluator.bundle import BundleError, loads_bundle

BASE = json.loads(
    (Path(__file__).parent / "fixtures" / "i8mr" / "i8_control.json").read_text(encoding="utf-8")
)


def _text(**meta: str) -> str:
    doc = json.loads(json.dumps(BASE))
    doc["meta"].update(meta)
    return json.dumps(doc)


@pytest.mark.parametrize("field", ["scenario_id", "run_id"])
@pytest.mark.parametrize("name", sorted(HOSTILE))
def test_hostile_ids_are_rejected(field: str, name: str) -> None:
    with pytest.raises(BundleError) as err:
        loads_bundle(_text(**{field: HOSTILE[name]}))
    assert any(p.startswith(f"meta.{field}:") for p in err.value.problems)
    assert HOSTILE[name] not in "\n".join(err.value.problems)  # the value is not echoed back


@pytest.mark.parametrize("value", ["", "a b", "a/b", "a:b", "é"])
def test_other_bad_ids_are_rejected(value: str) -> None:
    with pytest.raises(BundleError):
        loads_bundle(_text(scenario_id=value))


@pytest.mark.parametrize("value", ["MRV-27", "MRV-27.M16.s1.r1.U0xR1", "orc-amb_i7_orphan_debit", "x" * 200])
def test_real_ids_are_accepted(value: str) -> None:
    assert loads_bundle(_text(scenario_id=value, run_id=value)).meta.run_id == value


def test_all_committed_fixture_bundles_still_load() -> None:
    root = Path(__file__).resolve().parents[2]
    paths = [p for p in (root / "tests").rglob("*.json") if '"scenario_id"' in p.read_text(encoding="utf-8")]
    assert paths
    loaded = 0
    for p in paths:
        try:
            doc = json.loads(p.read_text(encoding="utf-8"))
        except ValueError:
            continue
        if isinstance(doc, dict) and isinstance(doc.get("meta"), dict) and "run_id" in doc["meta"]:
            try:
                loads_bundle(json.dumps(doc))
            except BundleError as exc:
                assert not any("not an identifier" in x for x in exc.problems), p
            loaded += 1
    assert loaded > 100
