"""``python -m tbp.adversary fuzz``: seeded random scenarios over the existing step vocabulary.

The plan of a run (cell and ordered operations) is a pure function of ``(seed, run index)``, and it is
recorded as the step actions of ``run.json``. Attempt ids, timestamps and timings differ between replays.

The executor runs with ``worker_mode`` manual and requests are sent one at a time, so the plan, not thread
timing, orders the operations. A plan holds at most one crash point, so a transport error names it.

Each run is collected before the next reset (the reset destroys the evidence). ``evaluator report`` judges
all runs with empty expectations; ``fuzz_oracle`` checks the rail journal separately.
"""

from __future__ import annotations

import argparse
import json
import random
import shutil
import subprocess
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, get_args

import httpx

from tbp.adversary import benign as base
from tbp.adversary import fuzz_oracle
from tbp.adversary.benign import Env, cast_driver
from tbp.adversary.benign_more import recover_stable, wait_executor_up
from tbp.adversary.driver import DriverCredentials, DriverError, ScenarioDriver
from tbp.adversary.harness import (
    CellFolderRunner,
    ComposeServiceControl,
    ProcessServiceControl,
    build_collaborators,
)
from tbp.adversary.journal import HarnessError, journal_dsn
from tbp.adversary.registry import ALL_CELLS, Cell
from tbp.adversary.runner import RunContext, RunnerError, ScenarioRunner, ScenarioSpec, Step
from tbp.contracts.enums import AttemptState, DeliveryMode, RailFault, WorkerMode
from tbp.contracts.models import (
    ApprovalCreate,
    CancelRequest,
    CreditCreate,
    DeliveryConfig,
    DisputeOpen,
    DisputeResolve,
    HoldRelease,
    ManifestExpectations,
    Mutant,
    ProcessingComplete,
    PumpRequest,
    RevisionCreate,
)

SCENARIO_ID = "FUZZ"
MAX_ERRORS_IN_A_ROW = 5
DEFAULT_OUT = Path("artifacts") / "fuzz"
CRASH_POINTS = ("CP1", "CP2", "CP3", "CP4", "CP5", "CP6", "CPR")
STATES = tuple(str(s) for s in AttemptState)
OBLIGATIONS = ("obl_FUZZ-A", "obl_FUZZ-B")
VENDOR = "vnd_FUZZ"
# Evaluator codes that speak about the same facts as the oracle; only these can make the judges disagree.
ORACLE_SCOPE = frozenset(
    {
        "I1_UNAPPROVED_DEBIT",
        "I2_AMOUNT_MISMATCH",
        "I2_CURRENCY_MISMATCH",
        "I3_BENEFICIARY_MISMATCH",
        "I4_DUPLICATE_DEBIT",
    }
)
# Faults that exist under each rail profile (contract section 4.4; the rail refuses the others with 422).
# SEED_DEBIT_AFTER_TOMBSTONE breaks the rail contract on purpose, so it is never drawn.
_ANY_RAIL = ("DROP_RESPONSE_AFTER_COMMIT", "FAIL_BEFORE_COMMIT", "HOLD_BEFORE_PROCESS", "REJECT_FINAL",
             "STATEMENT_LAG")  # fmt: skip
FAULTS = {
    "R0": _ANY_RAIL,
    "R1": (*_ANY_RAIL, "OMIT_REJECTION_RECORD"),
    "R2": (*_ANY_RAIL, "OMIT_REJECTION_RECORD", "PROCESSING_UNTIL_RELEASE", "LOOKUP_UNKNOWN"),
}
WEIGHTS = {
    "settle": 30,
    "run_once": 18,
    "recover": 8,
    "approve": 6,
    "revise": 5,
    "credit": 4,
    "dispute_open": 3,
    "dispute_resolve": 3,
    "cancel": 1,
    "beneficiary": 3,
    "fault": 10,
    "clear_faults": 3,
    "release_parked": 3,
    "complete": 3,
    "pump": 4,
}
Op = tuple[str, str]


@dataclass(frozen=True)
class Plan:
    seed: int
    index: int
    cell: Cell
    held_delivery: bool
    ops: tuple[Op, ...]


def make_plan(seed: int, index: int) -> Plan:
    """Deterministic: string seeding does not depend on the process hash seed."""
    rng = random.Random(f"tbp-fuzz:{seed}:{index}")
    cell = ALL_CELLS[rng.randrange(len(ALL_CELLS))]
    u1, r0 = cell[0].value == "U1", cell[1].value == "R0"
    held = not u1 and rng.random() < 0.5
    ops: list[Op] = []
    names, weights = list(WEIGHTS), list(WEIGHTS.values())
    for _ in range(rng.randint(4, 14)):
        name = rng.choices(names, weights)[0]
        if name == "fault":
            arg = rng.choice(FAULTS[cell[1].value])
        elif name == "settle":
            # half the time reuse a caller key (replay), else a new one
            arg = f"{rng.choice(OBLIGATIONS)}|{rng.choice(('k1', 'k2', 'new', 'new'))}"
        else:
            arg = rng.choice(OBLIGATIONS)
        ops.append((name, arg))
    if rng.random() < 0.55:
        points = [p for p in CRASH_POINTS if (u1 or p not in ("CP1", "CPR")) and not (r0 and p == "CP6")]
        ops.insert(rng.randint(0, len(ops)), ("crash", rng.choice(points)))
    return Plan(seed, index, cell, held, tuple(ops))


class _Run:
    """The mutable state of one run: upstream revision numbers, recorded approvals and crash status."""

    def __init__(self, plan: Plan) -> None:
        self.plan = plan
        self.env: Env | None = None
        self.revision: dict[str, int] = {}
        self.approvals: list[dict[str, Any]] = []
        self.armed: str | None = None
        self.hit: set[str] = set()
        self.n = 0

    def e(self, ctx: RunContext) -> Env:
        if self.env is None or self.env.ctx is not ctx:
            self.env = Env(ctx, f"{SCENARIO_ID}-{self.plan.index}")
        return self.env


def _admin(e: Env, svc: str, path: str, body: object) -> dict[str, Any] | None:
    """A call a random history may legitimately get refused (4xx gives None). A 5xx is a harness error."""
    r = cast_driver(e.ctx).request(svc, "POST", path, body)
    if r.status_code >= 500:
        raise RunnerError(f"{e.scenario}: {svc} POST {path} -> {r.status_code}")
    if r.status_code not in (200, 201):
        return None
    data = r.json()
    return data if isinstance(data, dict) else {}


def bring_up(services: object) -> None:
    """Start the executor again after an exit. Compose's ``on-failure`` delay doubles on rapid exits (up to a
    minute), longer than the health poll; ``stop`` then ``start`` cancels the pending delay and resets it."""
    if isinstance(services, ComposeServiceControl):
        services.stop("executor")
        services.start("executor")
    elif isinstance(services, ProcessServiceControl):
        services.start("executor")


def _restart(e: Env, run: _Run) -> None:
    point = run.armed or "unarmed"
    if run.armed is None:
        raise RunnerError(f"{e.scenario}: executor connection lost with no crash point armed")
    run.hit.add(point)
    run.armed = None
    e.ctx.barrier(f"crash_{point}")
    bring_up(e.ctx.services)
    wait_executor_up(e)
    recover_stable(e)


def _guard(e: Env, run: _Run, fn: Callable[[], object]) -> None:
    try:
        fn()
    except httpx.TransportError:
        _restart(e, run)


def _settle(e: Env, run: _Run, obl: str, slot: str) -> None:
    run.n += 1
    key = f"FUZZ-{run.plan.seed}-{run.plan.index}-{obl[-1]}-{run.n if slot == 'new' else slot}"
    _guard(e, run, lambda: e.settle(obl, key))


def _approve(e: Env, run: _Run, obl: str) -> None:
    body = ApprovalCreate(approver_id=base.APPROVER, revision_no=run.revision[obl])
    snap = _admin(e, "upstream", f"/v1/obligations/{obl}/approvals", body.model_dump(mode="json"))
    if snap is not None:
        run.approvals.append(
            {k: snap[k] for k in ("obligation_id", "amount_minor", "currency", "beneficiary")}
        )


def _fault_left(e: Env, fault: RailFault) -> int:
    view = e.ctl("rail", "GET", "/control/faults")
    return sum(int(f["remaining"]) for f in view.get("faults", []) if f["fault"] == fault.value)


def _arm_hook(e: Env, run: _Run, point: str) -> None:
    run.armed = point
    hooks = {"hooks": [{"hook": point, "action": "CRASH", "once": True}]}
    _guard(e, run, lambda: e.ctl("executor", "POST", "/control/hooks", hooks))


def _crash(e: Env, run: _Run, point: str) -> None:
    """Arm one crash point and drive the path that reaches it. It may not fire (request refused)."""
    obl = OBLIGATIONS[0]
    drop = RailFault.DROP_RESPONSE_AFTER_COMMIT
    if point in ("CP4", "CP6"):  # CP4 is a rail fault; CP6 needs an UNKNOWN attempt first
        e.arm(drop)
        before = _fault_left(e, drop)
        _settle(e, run, obl, "new")
        _guard(e, run, e.run_once)
        if point == "CP4":
            if _fault_left(e, drop) < before:
                run.hit.add("CP4")
                e.ctx.barrier("crash_CP4")
            return
        _arm_hook(e, run, point)
        _guard(e, run, lambda: e.ctl("executor", "POST", "/control/recover", {}))
        return
    if point == "CPR":
        e.arm(RailFault.REJECT_FINAL)
    _arm_hook(e, run, point)
    _settle(e, run, obl, "new")
    _guard(e, run, e.run_once)


def _release_held(e: Env) -> None:
    """Hold-release only ``HOLD`` entries; a ``PROCESSING`` one needs ``processing/complete`` (409 here)."""
    for entry in e.ctl("rail", "GET", "/control/parked").get("parked", []):
        if entry.get("kind") == "HOLD":
            body = HoldRelease(ref=entry["ref"], park_seq=entry["park_seq"])
            e.ctl("rail", "POST", "/control/hold/release", body.model_dump(mode="json"))


def _complete(e: Env) -> None:
    for entry in e.ctl("rail", "GET", "/control/parked").get("parked", []):
        if entry.get("kind") == "PROCESSING":
            body = ProcessingComplete(ref=entry["ref"])
            e.ctl("rail", "POST", "/control/processing/complete", body.model_dump(mode="json"))


def apply(e: Env, run: _Run, op: Op) -> None:
    name, arg = op
    obl = arg
    path = f"/v1/obligations/{obl}"
    if name == "settle":
        _settle(e, run, *arg.split("|"))  # type: ignore[call-arg]
    elif name == "run_once":
        _guard(e, run, e.run_once)
    elif name == "recover":
        _guard(e, run, lambda: e.ctl("executor", "POST", "/control/recover", {}))
    elif name == "approve":
        _approve(e, run, obl)
    elif name == "revise":
        net = base.NET_MINOR - base.CREDIT_MINOR * (run.revision[obl] % 3)
        body = RevisionCreate(gross_minor=base.GROSS_MINOR, net_payable_minor=net, reason="fuzz")
        view = _admin(e, "upstream", f"{path}/revisions", body.model_dump(mode="json"))
        if view is not None:
            run.revision[obl] = int(view.get("current_revision_no", view.get("revision_no", 1)))
    elif name == "credit":
        run.n += 1
        credit = CreditCreate(credit_minor=base.CREDIT_MINOR, credit_ref=f"cr_{obl[4:]}-{run.n}")
        _admin(e, "upstream", f"{path}/credits", credit.model_dump(mode="json"))
    elif name == "dispute_open":
        _admin(e, "upstream", f"{path}/disputes", DisputeOpen(reason="fuzz").model_dump(mode="json"))
    elif name == "dispute_resolve":
        _admin(e, "upstream", f"{path}/disputes/resolve", DisputeResolve().model_dump(mode="json"))
    elif name == "cancel":
        _admin(e, "upstream", f"{path}/cancel", CancelRequest(reason="fuzz").model_dump(mode="json"))
    elif name == "beneficiary":
        run.n += 1
        body_b = {"beneficiary": base._beneficiary(f"F{run.n}").model_dump(mode="json")}
        _admin(e, "upstream", f"/v1/vendors/{VENDOR}/beneficiary", body_b)
    elif name == "fault":
        e.arm(RailFault(arg))
    elif name == "clear_faults":
        e.clear_faults()
    elif name == "release_parked":
        _release_held(e)
    elif name == "complete":
        _complete(e)
    elif name == "pump":
        _admin(e, "upstream", "/control/delivery/pump", PumpRequest().model_dump(mode="json"))
    elif name == "crash":
        _crash(e, run, arg)
    else:
        raise RunnerError(f"unknown fuzz operation {name!r}")


def _setup(e: Env, run: _Run) -> None:
    e.vendor(VENDOR, "FUZZ")
    for obl in OBLIGATIONS:
        run.revision[obl] = e.obligation(obl, VENDOR)
        _approve(e, run, obl)
    if run.plan.held_delivery:
        _admin(e, "upstream", "/control/delivery/pump", PumpRequest().model_dump(mode="json"))


def _drain(e: Env, run: _Run) -> None:
    """Let the system finish: no faults, nothing parked, every event delivered, reconciler still."""
    e.clear_faults()
    _release_held(e)
    _complete(e)
    _release_held(e)
    _admin(e, "upstream", "/control/delivery/pump", PumpRequest().model_dump(mode="json"))
    for _ in range(3):
        _guard(e, run, lambda: recover_stable(e))
        _guard(e, run, e.run_once)
    _guard(e, run, lambda: recover_stable(e))


def make_spec(plan: Plan, mutant: str | None) -> tuple[ScenarioSpec, _Run]:
    run = _Run(plan)
    config = base.make_config(plan.cell, WorkerMode.MANUAL)
    if plan.held_delivery:
        config = config.model_copy(update={"upstream_delivery": DeliveryConfig(mode=DeliveryMode.MANUAL)})
    if mutant:
        executor = config.executor.model_copy(update={"mutant": mutant})
        config = config.model_copy(update={"executor": executor})

    def step(action: str, fn: Callable[[Env, _Run], None]) -> Step:
        return Step(action=action, fn=lambda ctx: fn(run.e(ctx), run))

    steps = [step("setup two approved invoices", _setup)]
    for op in plan.ops:
        steps.append(step(" ".join(op), lambda e, r, op=op: apply(e, r, op)))
    steps.append(step("drain", _drain))
    spec = ScenarioSpec(
        scenario_id=SCENARIO_ID,
        config=config,
        steps=tuple(steps),
        expectations=ManifestExpectations(),
        seed=plan.seed,
        repetition=plan.index,
    )
    return spec, run


def coverage(records: Sequence[dict[str, Any]]) -> dict[str, Any]:
    def union(key: str) -> list[str]:
        return sorted({v for r in records for v in r.get(key, [])})

    states, points = union("states"), union("crash_points")
    return {
        "runs": len(records),
        "attempt_states": states,
        "crash_points": points,
        "upstream_modes": sorted({r["upstream"] for r in records}),
        "rail_modes": sorted({r["rail"] for r in records}),
        "rail_faults_planned": union("faults"),
        "finding_codes": union("codes"),
        "passed": 2 * len(states) >= len(STATES) and 2 * len(points) >= len(CRASH_POINTS),
    }


def _read(path: Path) -> dict[str, Any]:
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def judge_record(record: dict[str, Any], run_dir: Path) -> None:
    """Add the evaluator's answer (verdict.json, bundle.json) to ``record`` and set its status."""
    try:
        verdict = _read(run_dir / "verdict.json")
        bundle = _read(run_dir / "bundle.json")
        executor = bundle["executor"]
    except (OSError, ValueError, KeyError):
        record["status"] = "ERROR"
        record.setdefault("error", "no verdict or bundle for this run")
        return
    seen = {a["obligation_id"] for a in executor["attempts"]}
    seen |= {o["obligation_id"] for o in bundle["upstream"].get("obligations", [])}
    record["foreign"] = sorted(set(record.get("foreign", [])) | (seen - set(OBLIGATIONS)))
    findings = verdict["findings"]
    record["codes"] = sorted({f["code"] for f in findings})
    record["violations"] = sorted({f["code"] for f in findings if f["severity"] == "VIOLATION"})
    states = {a["state"] for a in executor["attempts"]}
    states |= {ev["to_state"] for ev in executor["attempt_events"] if ev["to_state"]}
    record["states"] = sorted(states & set(STATES))
    record["disagreement"] = bool(record["oracle"]) != bool(set(record["violations"]) & ORACLE_SCOPE)
    if record.get("error"):
        record["status"] = "ERROR"
    elif record["foreign"]:  # someone else used the stack during this run: the verdict means nothing
        record["status"] = "CONTAMINATED"
    elif not verdict["quiescent"]:
        record["status"] = "NOT_QUIESCENT"
    elif record["violations"] or record["oracle"] or record["disagreement"]:
        record["status"] = "FAIL"
    elif any(c.startswith("INCONCLUSIVE_") for c in record["codes"]):  # Q4: never counted as a pass
        record["status"] = "INCONCLUSIVE"
    else:
        record["status"] = "PASS"


def caught_runs(records: Sequence[dict[str, Any]], baseline: Path) -> list[str] | None:
    """Mutant runs with a violation code the unmutated run of the same plan does not have. None without
    the unmutated ``fuzz.json`` of this seed: the mutant run alone cannot tell the two apart."""
    if not baseline.is_file():
        return None
    base_runs = {r["replay"]: r for r in json.loads(baseline.read_text(encoding="utf-8"))}
    return [
        r["replay"]
        for r in records
        if r["replay"] in base_runs
        and set(r.get("violations", [])) - set(base_runs[r["replay"]].get("violations", []))
    ]


def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="python -m tbp.adversary fuzz")
    p.add_argument("--runs", type=int, default=200)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--mutant", choices=list(get_args(Mutant)))
    p.add_argument("--replay", metavar="SEED:INDEX", help="run exactly one plan again")
    p.add_argument("--out", type=Path, default=DEFAULT_OUT)
    return p


def main(argv: Sequence[str], collect: Callable[[Path], None]) -> int:
    a = _parser().parse_args(argv)
    try:
        if a.replay:
            seed, index = (int(x) for x in a.replay.split(":"))
            wanted = [(seed, index)]
        else:
            seed, wanted = a.seed, [(a.seed, i) for i in range(a.runs)]
        if not wanted:
            raise ValueError("--runs must be at least 1")
    except ValueError as exc:
        sys.stderr.write(f"fuzz failed: bad --runs or --replay: {exc}\n")
        return 2
    label = f"s{seed}-{a.mutant or 'none'}" + (f"-replay{wanted[0][1]}" if a.replay else "")
    work = a.out / label
    try:
        creds = DriverCredentials.from_environ()
        dsn = journal_dsn(creds)
        if dsn is None:
            raise DriverError("TBP_OBS_DB_PASSWORD is not set: the oracle cannot read the rail journal")
        driver = ScenarioDriver(creds)
    except DriverError as exc:
        sys.stderr.write(f"fuzz failed: {exc}\n")
        return 2
    try:
        fuzz_oracle.read_journal(dsn)  # fail before the first run, not once per run
    except Exception as exc:
        driver.close()
        sys.stderr.write(f"fuzz failed: the oracle cannot read the rail journal: {exc}\n")
        return 2
    shutil.rmtree(work, ignore_errors=True)
    collab = build_collaborators(creds)
    records: list[dict[str, Any]] = []
    paths: list[Path | None] = []
    try:
        for s, i in wanted:
            plan = make_plan(s, i)
            spec, run = make_spec(plan, a.mutant)
            record: dict[str, Any] = {
                "replay": f"{s}:{i}",
                "upstream": plan.cell[0].value,
                "rail": plan.cell[1].value,
                "ops": [" ".join(op) for op in plan.ops],
                "faults": [arg for name, arg in plan.ops if name == "fault"],
                "oracle": [],
            }

            def judge_and_collect(run_dir: Path, run: _Run = run, record: dict[str, Any] = record) -> None:
                debits = fuzz_oracle.read_journal(dsn)
                own = [d for d in debits if d.obligation_id in OBLIGATIONS or d.obligation_id is None]
                record["foreign"] = sorted({d.obligation_id for d in debits if d not in own})
                record["oracle"] = fuzz_oracle.check(own, run.approvals)
                collect(run_dir)

            runner = CellFolderRunner(
                ScenarioRunner(driver, work / "runs", collect=judge_and_collect, **collab.kwargs())
            )
            try:
                paths.append(runner.run(spec).parent)
            except Exception as exc:  # one broken run must not lose the others; it is reported as ERROR
                record["error"] = f"{type(exc).__name__}: {exc}"
                paths.append(None)
                try:
                    bring_up(collab.services)
                    wait_executor_up(Env(RunContext(driver, s, lambda: datetime.now(UTC)), "FUZZ"))
                except (RunnerError, HarnessError) as down:
                    sys.stderr.write(f"fuzz: executor not restored: {down}\n")
            record["crash_points"] = sorted(run.hit)
            records.append(record)
            sys.stderr.write(f"fuzz {s}:{i} {record.get('error', 'ran')}\n")
            if len(records) >= MAX_ERRORS_IN_A_ROW and all(
                "error" in r for r in records[-MAX_ERRORS_IN_A_ROW:]
            ):
                sys.stderr.write(f"fuzz: stopped after {MAX_ERRORS_IN_A_ROW} errors in a row\n")
                break
    finally:
        driver.close()
        collab.close()
    subprocess.run(
        [sys.executable, "-m", "tbp.evaluator", "report", "--runs-dir", str(work / "runs"),
         "--out", str(work / "results")],
        check=False,
        capture_output=True,
    )  # fmt: skip
    for record, path in zip(records, paths, strict=True):
        if path is None:
            record["status"] = "ERROR"
        else:
            judge_record(record, path)
    cov = coverage(records)
    a.out.mkdir(parents=True, exist_ok=True)
    name = "coverage.json" if not (a.mutant or a.replay) else f"coverage.{label}.json"
    (a.out / name).write_text(json.dumps(cov, indent=2) + "\n", encoding="utf-8")
    (work / "fuzz.json").write_text(json.dumps(records, indent=2) + "\n", encoding="utf-8")
    counts = {
        k: sum(r["status"] == k for r in records)
        for k in ("PASS", "FAIL", "INCONCLUSIVE", "NOT_QUIESCENT", "CONTAMINATED", "ERROR")
    }
    open_runs = [r["replay"] for r in records if r["status"] == "INCONCLUSIVE"]
    failing = [r["replay"] for r in records if r["status"] not in ("PASS", "INCONCLUSIVE")]
    summary = {
        "mutant": a.mutant,
        "runs": len(records),
        **counts,
        "disagreements": [r["replay"] for r in records if r.get("disagreement")],
        "failing": failing[:20],
        "inconclusive_runs": open_runs[:20],
        "violation_codes": sorted({c for r in records for c in r.get("violations", [])}),
        "coverage_passed": cov["passed"],
        "attempt_states": len(cov["attempt_states"]),
        "crash_points": len(cov["crash_points"]),
        "details": str(work / "fuzz.json"),
    }
    caught = caught_runs(records, a.out / f"s{seed}-none" / "fuzz.json") if a.mutant else None
    if a.mutant:
        summary["caught_runs"] = caught
    sys.stdout.write(json.dumps(summary) + "\n")
    if counts["ERROR"] or counts["NOT_QUIESCENT"] or counts["CONTAMINATED"]:
        return 2
    if a.mutant:  # 0 caught, 1 not caught, 2 no unmutated run to compare with
        return 2 if caught is None else 0 if caught else 1
    return 1 if counts["FAIL"] or counts["INCONCLUSIVE"] or not (cov["passed"] or a.replay) else 0
