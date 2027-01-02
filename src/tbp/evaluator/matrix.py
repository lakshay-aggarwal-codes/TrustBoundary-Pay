"""Guarantee matrix (contract section 7): expected cells as data, observed cells from findings, mismatches.

Section 7 is a set of hypotheses. This module encodes them verbatim and compares them with what the campaign
observed, so a hypothesis the campaign refutes shows up as a mismatch and never as an error.

Observed values per (invariant, cell) come from the findings of the non-mutant, non-crash runs of that cell:

- a VIOLATION finding of the invariant                 -> ``VIOLATED`` (no section 7 cell allows it)
- an UNRESOLVED_MANUAL_REVIEW finding (invariant I7)   -> ``MANUAL``
- any other UNRESOLVED finding                          -> ``OTHER_UNRESOLVED`` (no section 7 cell allows it)
- RESIDUAL_U0_UNDELIVERED                               -> ``NOT_ESTABLISHED``
- any other RESIDUAL finding                            -> ``DETECTED``
- no finding of the invariant in any run of the cell    -> ``PREVENTED``

``PREVENTED`` is the absence of a finding in the runs that were made. It is not a proof.
- an ``INCONCLUSIVE_*`` finding of the invariant       -> ``INCONCLUSIVE`` (never read as PREVENTED)

Other INFO findings, and invariants outside I1 to I8 (``MR``, ``RAIL``, meta), are not in the matrix.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from tbp.contracts.enums import Severity
from tbp.contracts.models import Finding

PREVENTED = "PREVENTED"
DETECTED = "DETECTED"
MANUAL = "MANUAL"
NOT_ESTABLISHED = "NOT_ESTABLISHED"
VIOLATED = "VIOLATED"
OTHER_UNRESOLVED = "OTHER_UNRESOLVED"
INCONCLUSIVE = "INCONCLUSIVE"

CELLS: tuple[str, ...] = ("U0xR0", "U0xR1", "U0xR2", "U1xR0", "U1xR1", "U1xR2")
INVARIANTS: tuple[str, ...] = tuple(f"I{n}" for n in range(1, 9))

OUTSIDE_EXPECTED = "OBSERVED_OUTSIDE_EXPECTED"
NOT_OBSERVED = "EXPECTED_NOT_OBSERVED"

_P, _D, _M, _N = PREVENTED, DETECTED, MANUAL, NOT_ESTABLISHED

# Section 7, one row per invariant, columns in the order of CELLS. ``text`` is the contract cell text exactly
# as written (``same`` stays ``same``); ``allowed`` is the set of values that text allows, with ``same``
# expanded. A cell that lists alternatives separated by ``/`` or ``;`` or ``if`` allows each of them.
_ROWS: dict[str, tuple[tuple[str, tuple[str, ...]], ...]] = {
    "I1": tuple(("PREVENTED", (_P,)) for _ in CELLS),
    "I2": tuple(("PREVENTED", (_P,)) for _ in CELLS),
    "I3": (
        ("NOT_ESTABLISHED (undelivered change)", (_N,)),
        ("same", (_N,)),
        ("same", (_N,)),
        ("PREVENTED before fence", (_P,)),
        ("PREVENTED before fence", (_P,)),
        ("PREVENTED before fence", (_P,)),
    ),
    "I4": (
        ("PREVENTED (local) / MANUAL on ambiguity", (_P, _M)),
        ("PREVENTED", (_P,)),
        ("PREVENTED", (_P,)),
        ("PREVENTED / MANUAL", (_P, _M)),
        ("PREVENTED", (_P,)),
        ("PREVENTED", (_P,)),
    ),
    "I5": (
        ("NOT_ESTABLISHED for undelivered; DETECTED after dispatch", (_N, _D)),
        ("same", (_N, _D)),
        ("DETECTED; cancel possible case 4", (_D,)),
        ("PREVENTED before fence; DETECTED after", (_P, _D)),
        ("same", (_P, _D)),
        ("same + cancel case 4", (_P, _D)),
    ),
    "I6": tuple(("PREVENTED", (_P,)) for _ in CELLS),
    "I7": (
        ("MANUAL (false unknown)", (_M,)),
        ("MANUAL if invalidated else PREVENTED", (_M, _P)),
        ("PREVENTED", (_P,)),
        ("MANUAL", (_M,)),
        ("MANUAL if invalidated else PREVENTED", (_M, _P)),
        ("PREVENTED", (_P,)),
    ),
    "I8": tuple(("PREVENTED", (_P,)) for _ in CELLS),
}

CONTRACT_TEXT: dict[str, dict[str, str]] = {
    inv: {c: row[i][0] for i, c in enumerate(CELLS)} for inv, row in _ROWS.items()
}


def expected_matrix() -> dict[str, dict[str, dict[str, Any]]]:
    """Section 7 as ``{invariant: {cell: {"allowed": [...], "contract_text": str}}}``."""
    return {
        inv: {c: {"allowed": sorted(row[i][1]), "contract_text": row[i][0]} for i, c in enumerate(CELLS)}
        for inv, row in _ROWS.items()
    }


def _value(f: Finding) -> str | None:
    if f.invariant in INVARIANTS and f.code.startswith("INCONCLUSIVE_"):
        return INCONCLUSIVE  # never read as PREVENTED
    if f.invariant not in INVARIANTS or f.severity == Severity.INFO:
        return None
    if f.severity == Severity.VIOLATION:
        return VIOLATED
    if f.severity == Severity.UNRESOLVED:
        return MANUAL if f.code == "UNRESOLVED_MANUAL_REVIEW" else OTHER_UNRESOLVED
    if f.severity == Severity.RESIDUAL:
        return NOT_ESTABLISHED if f.code == "RESIDUAL_U0_UNDELIVERED" else DETECTED
    return None


def observed_matrix(by_cell: Mapping[str, Iterable[Finding]]) -> dict[str, dict[str, list[str]]]:
    """``{cell: {invariant: [values]}}`` for every cell in ``by_cell``; cells never run are omitted."""
    out: dict[str, dict[str, list[str]]] = {}
    for cell, findings in by_cell.items():
        vals: dict[str, set[str]] = {inv: set() for inv in INVARIANTS}
        for f in findings:
            v = _value(f)
            if v is not None:
                vals[f.invariant].add(v)
        out[cell] = {inv: sorted(s) if s else [PREVENTED] for inv, s in vals.items()}
    return out


def compare(
    observed: Mapping[str, Mapping[str, list[str]]],
    by_cell: Mapping[str, Iterable[Finding]] | None = None,
    expected: Mapping[str, Mapping[str, Mapping[str, Any]]] | None = None,
) -> list[dict[str, Any]]:
    """Every cell where the observed values are not what section 7 allows.

    ``OBSERVED_OUTSIDE_EXPECTED``: at least one observed value is not allowed by the cell text.
    ``EXPECTED_NOT_OBSERVED``: only ``PREVENTED`` was observed (no finding) where the cell text does not allow
    ``PREVENTED``, so no run exercised the weaker outcome the contract expects. The kind is a reading aid; the
    entry is a mismatch either way. A cell that was not run is not compared.
    """
    exp = expected if expected is not None else expected_matrix()
    codes: dict[tuple[str, str], set[str]] = {}
    for cell, findings in (by_cell or {}).items():
        for f in findings:
            if _value(f) is not None:
                codes.setdefault((cell, f.invariant), set()).add(f.code)
    out: list[dict[str, Any]] = []
    for inv in INVARIANTS:
        for cell in CELLS:
            if cell not in observed:
                continue
            allowed = set(exp[inv][cell]["allowed"])
            seen = set(observed[cell][inv])
            if seen <= allowed:
                continue
            kind = NOT_OBSERVED if seen == {PREVENTED} else OUTSIDE_EXPECTED
            out.append(
                {
                    "invariant": inv,
                    "cell": cell,
                    "kind": kind,
                    "expected": sorted(allowed),
                    "contract_text": exp[inv][cell]["contract_text"],
                    "observed": sorted(seen),
                    "finding_codes": sorted(codes.get((cell, inv), set())),
                }
            )
    return out
