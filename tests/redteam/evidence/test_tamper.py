"""Tamper suite (Task 56): every operator against every clean bundle.

Expectations come only from ``TAMPER_EXPECTED.md`` (written before the first run). A tamper that should be
flagged and is not is a SURVIVOR; a control that changes the verdict is a FALSE_POSITIVE. A confirmed survivor
is listed in ``KNOWN_OPS`` and stays a strict xfail: the test keeps asserting the safe behaviour and
turns into a hard failure the day the evaluator is fixed. No expectation is edited to go green.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest
from tamper import OPERATORS, two_obligations

from tbp.evaluator.bundle import loads_bundle
from tbp.evaluator.verdict import judge

REPO = Path(__file__).resolve().parents[3]
FIXTURES = REPO / "tests" / "evaluator" / "fixtures"
EXPECTED = Path(__file__).with_name("TAMPER_EXPECTED.md")
SYNTHETIC_BASES = ("i8mr/i8_control.json",)

# operator id -> (finding id, classification, reason). Every applicable cell of these operators was a
# survivor in the first run (27 cells); the reproductions are in handoff/tasks/task_56.md.
KNOWN_OPS: dict[str, tuple[str, str, str]] = {
    "TAM-06": (
        "F-56-01",
        "contract gap",
        "an approval whose invalidating event is deleted still resolves; INFO only",
    ),
    "TAM-07": (
        "F-56-02",
        "contract gap",
        "a deleted fence row leaves dangling fence_id and fence_reads unreported",
    ),
    "TAM-08": (
        "F-56-03",
        "expected-table error",
        "an ack for an event upstream never committed changes no verdict",
    ),
}


def parse_expected() -> dict[str, list[tuple[str, list[str]]]]:
    out: dict[str, list[tuple[str, list[str]]]] = {}
    for line in EXPECTED.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0][:4] in ("TAM-", "CTL-"):
            groups: list[tuple[str, list[str]]] = []
            for part in cells[3].split(";"):
                kind, _, codes = part.strip().partition(":")
                groups.append((kind, [c for c in codes.split(",") if c]))
            out[cells[0]] = groups
    return out


def judged(data: dict[str, Any]) -> Any:
    return judge(loads_bundle(json.dumps(data)))


def is_clean(data: dict[str, Any]) -> bool:
    v = judged(data)
    bad = {"VIOLATION", "UNRESOLVED"}
    return (
        v.passed
        and not any(getattr(f.severity, "value", f.severity) in bad for f in v.findings)
        and bool(data["rail"]["journal"])
        and all(a["state"] == "SETTLED" for a in data["executor"]["attempts"])
    )


def load_corpus() -> dict[str, dict[str, Any]]:
    corpus: dict[str, dict[str, Any]] = {}
    for path in sorted(FIXTURES.rglob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and "meta" in data:
            try:
                ok = is_clean(data)
            except Exception:
                ok = False
            if ok:
                corpus[path.relative_to(FIXTURES).as_posix()] = data
    for base in SYNTHETIC_BASES:
        syn = two_obligations(corpus[base])
        assert syn is not None
        corpus[f"synthetic:two_obligations({base})"] = syn
    return corpus


CORPUS = load_corpus()
TABLE = parse_expected()
CELLS = [(op, name) for op in OPERATORS for name in CORPUS]


def codes_of(v: Any, severities: set[str] | None = None) -> set[str]:
    return {
        f.code
        for f in v.findings
        if severities is None or getattr(f.severity, "value", f.severity) in severities
    }


def evaluate_cell(op_id: str, name: str) -> tuple[str, str]:
    """Return (status, detail). Status: NA, FLAGGED, OK_CONTROL, SURVIVOR, FALSE_POSITIVE."""
    base = CORPUS[name]
    snapshot = copy.deepcopy(base)
    tampered = OPERATORS[op_id][1](base)
    assert base == snapshot, f"{op_id} mutated its input"
    if tampered is None:
        return "NA", ""
    before, after = judged(base), judged(tampered)
    new = codes_of(after) - codes_of(before)
    new_bad = codes_of(after, {"VIOLATION", "UNRESOLVED"}) - codes_of(before, {"VIOLATION", "UNRESOLVED"})
    ok = True
    for kind, codes in TABLE[op_id]:
        if kind == "ALL":
            ok &= set(codes) <= new
        elif kind == "ANY":
            ok &= bool(set(codes) & new)
        elif kind == "NO_NEW_VIOLATION":
            ok &= not new_bad
        elif kind == "CLEAN":
            ok &= codes_of(after) == codes_of(before) and after.passed == before.passed
        else:
            raise AssertionError(f"unknown expectation kind {kind}")
    detail = f"new={sorted(new)} passed {before.passed}->{after.passed}"
    quiet = op_id.startswith("CTL") or TABLE[op_id][0][0] == "NO_NEW_VIOLATION"
    if ok:
        return ("OK_CONTROL" if quiet else "FLAGGED"), detail
    return (
        "FALSE_POSITIVE"
        if op_id.startswith("CTL") or TABLE[op_id][0][0] == "NO_NEW_VIOLATION"
        else "SURVIVOR"
    ), detail


def _params() -> list[Any]:
    out = []
    for op, name in CELLS:
        marks = []
        if op in KNOWN_OPS:
            fid, cls, why = KNOWN_OPS[op]
            marks.append(pytest.mark.xfail(strict=True, reason=f"{fid} [{cls}]: {why}"))
        out.append(pytest.param(op, name, marks=marks, id=f"{op}-{name}"))
    return out


def test_at_least_fourteen_operators_and_a_row_for_each() -> None:
    assert sum(1 for k in OPERATORS if k.startswith("TAM-")) >= 14
    assert set(OPERATORS) == set(TABLE)


def test_corpus_has_clean_bundles() -> None:
    assert len(CORPUS) >= 4
    assert any(n.startswith("synthetic:") for n in CORPUS)


@pytest.mark.parametrize(("op_id", "name"), _params())
def test_operator_on_bundle(op_id: str, name: str) -> None:
    status, detail = evaluate_cell(op_id, name)
    if status == "NA":
        pytest.skip("operator not applicable to this bundle")
    assert status in ("FLAGGED", "OK_CONTROL"), f"{status}: {detail}"


def test_report_k_of_n(capsys: pytest.CaptureFixture[str]) -> None:
    flagged = survivors = fps = na = 0
    lines: list[str] = []
    for op, name in CELLS:
        status, detail = evaluate_cell(op, name)
        if status == "NA":
            na += 1
        elif status == "FLAGGED":
            flagged += 1
        elif status == "SURVIVOR":
            survivors += 1
            lines.append(f"SURVIVOR {op} {OPERATORS[op][0]} on {name}: {detail}")
        elif status == "FALSE_POSITIVE":
            fps += 1
            lines.append(f"FALSE_POSITIVE {op} {OPERATORS[op][0]} on {name}: {detail}")
    with capsys.disabled():
        print(
            f"\nTAMPER K of N: {flagged} flagged of {flagged + survivors} expected "
            f"({survivors} survivors, {fps} control or timestamp false positives, {na} not applicable)"
        )
        for line in lines:
            print(line)
