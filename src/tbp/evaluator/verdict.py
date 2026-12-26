"""Scenario pass rule (contract section 11.3).

A scenario passes iff ``expected_findings`` are a subset of the observed codes, ``forbidden_findings``
do not intersect them, no observed VIOLATION lies outside ``expected_findings``, ``expected_attempt_states``
and ``expected_debits`` match, and the run was quiescent. The rule reads only the bundle and the findings.
"""

from __future__ import annotations

from collections import Counter

from pydantic import BaseModel

from tbp.contracts.enums import Severity
from tbp.contracts.models import EvidenceBundle, Finding
from tbp.evaluator.engine import evaluate
from tbp.evaluator.mapping import attempts_by_ref, debit_obligation, map_debit


class Verdict(BaseModel):
    run_id: str
    scenario_id: str
    upstream_mode: str
    rail_profile: str
    mutant: str | None
    seed: int
    passed: bool
    quiescent: bool
    reasons: list[str]
    findings: list[Finding]


def debits_per_obligation(bundle: EvidenceBundle) -> Counter[str]:
    """Journal debits counted per obligation (mapped through the attempt, else the journal metadata)."""
    by_ref = attempts_by_ref(bundle.executor.attempts)
    counts: Counter[str] = Counter()
    for j in bundle.rail.journal:
        obl = debit_obligation(j, map_debit(j, by_ref))
        if obl is not None:
            counts[obl] += 1
    return counts


def attempt_states_per_obligation(bundle: EvidenceBundle) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for a in bundle.executor.attempts:
        out.setdefault(a.obligation_id, []).append(str(a.state))
    return {k: sorted(v) for k, v in out.items()}


def pass_reasons(bundle: EvidenceBundle, findings: list[Finding]) -> list[str]:
    """Empty list iff the scenario passes. Each entry names one failed clause."""
    exp = bundle.scenario.manifest.expectations
    observed = {f.code for f in findings}
    reasons: list[str] = []
    if not bundle.meta.quiescent:
        reasons.append("NOT_QUIESCENT: run invalid")
    # F-09 (lead ruling, 2026-12-26): a run that shows nothing is invalid and never passes. A scenario
    # that expects no settlement must say so (expected states, debits or findings).
    stated = exp.expected_attempt_states or exp.expected_debits or exp.expected_findings
    if not bundle.upstream.obligations or not (bundle.executor.attempts or bundle.rail.journal or stated):
        reasons.append("NO_EVIDENCE: run invalid")
    for code in sorted(set(exp.expected_findings) - observed):
        reasons.append(f"MISSING_EXPECTED_FINDING: {code}")
    for code in sorted(set(exp.forbidden_findings) & observed):
        reasons.append(f"FORBIDDEN_FINDING_OBSERVED: {code}")
    expected = set(exp.expected_findings)
    for code in sorted({f.code for f in findings if f.severity == Severity.VIOLATION} - expected):
        reasons.append(f"UNEXPECTED_VIOLATION: {code}")
    states = attempt_states_per_obligation(bundle)
    for obl, want in sorted(exp.expected_attempt_states.items()):
        got = states.get(obl, [])
        if got != sorted(want):
            reasons.append(f"ATTEMPT_STATES_MISMATCH: {obl} expected {sorted(want)} observed {got}")
    debits = debits_per_obligation(bundle)
    for obl, n in sorted(exp.expected_debits.items()):
        if debits.get(obl, 0) != n:
            reasons.append(f"DEBITS_MISMATCH: {obl} expected {n} observed {debits.get(obl, 0)}")
    return reasons


def judge(bundle: EvidenceBundle, findings: list[Finding] | None = None) -> Verdict:
    found = evaluate(bundle) if findings is None else findings
    reasons = pass_reasons(bundle, found)
    m = bundle.meta
    return Verdict(
        run_id=m.run_id,
        scenario_id=m.scenario_id,
        upstream_mode=str(m.upstream_mode),
        rail_profile=str(m.rail_profile),
        mutant=None if m.mutant is None else str(m.mutant),
        seed=m.seed,
        passed=not reasons,
        quiescent=m.quiescent,
        reasons=reasons,
        findings=found,
    )
