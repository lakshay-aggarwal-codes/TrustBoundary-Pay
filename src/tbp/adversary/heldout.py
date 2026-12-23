"""Run the held-out mutants H01..H08 and print the report (Task 83).

``python -m tbp.adversary.heldout [--dry-run]``. For each switch: recreate the executor with the switch
unset, run the control; recreate it with ``TBP_HELD_MUTANT=H0n``, run the same scenario. Verdicts come from
the evaluator. The report goes to stdout, progress to stderr. Local compose project only.

The mutated run keeps the control expectations: the evaluator emits ``FALSE_REJECTION`` only when a run
declares no expected findings, so expected codes are compared here and never written into the run.
"""

from __future__ import annotations

import dataclasses
import os
import subprocess
import sys
from collections.abc import Callable, Sequence
from pathlib import Path

import httpx

from tbp.adversary import benign as base
from tbp.adversary import benign_more, crash, mutate
from tbp.adversary.benign import BenignSetupError, Env, cast_driver
from tbp.adversary.harness import build_runner, repo_root
from tbp.adversary.registry import Cell, ScenarioRegistry, load_scenario_registry
from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import (
    DeliveryMode,
    HookName,
    PumpOrder,
    RailFault,
    RailProfile,
    UpstreamMode,
    WorkerMode,
)
from tbp.contracts.models import ApprovalCreate, DeliveryConfig, PumpRequest

OVERRIDE = "src/tbp/adversary/heldout.compose.yml"
RUNS_DIR = Path("artifacts/heldout")
Steps = list[tuple[str, Callable[[Env], None]]]


def _cell(name: str) -> Cell:
    u, r = name.split("x")
    return UpstreamMode(u), RailProfile(r)


def _approved(e: Env, vendor: str, obl: str) -> None:
    e.vendor(vendor, vendor[4:])
    e.approve(obl, e.obligation(obl, vendor))


def _settle(obl: str) -> Callable[[Env], None]:
    def run(e: Env) -> None:
        e.settle(obl)

    return run


def _tolerant(e: Env, path: str) -> None:
    """A control call whose failure under a mutant is part of the behaviour (H03: unique index)."""
    r = cast_driver(e.ctx).request("executor", "POST", path, {})
    e.seen.append({"_http": r.status_code, "_path": path})
    if r.status_code >= 500:
        # The server drops the keep-alive connection after an unhandled error: spend it here.
        try:
            cast_driver(e.ctx).request("executor", "GET", "/health")
        except httpx.TransportError:
            pass


def _spec(
    sid: str,
    cell: Cell,
    steps: Steps,
    states: list[str],
    debits: int,
    obl: str,
    worker: WorkerMode = WorkerMode.MANUAL,
) -> ScenarioSpec:
    return base._spec(sid, cell, steps, base._expect({obl: states}, {obl: debits}), worker)


def ho_01(cell: Cell) -> ScenarioSpec:
    """HELD-01: agent principal approves; upstream accepts only because SoD is off."""
    o, v = "obl_HO01-A", "vnd_HO01"

    def setup(e: Env) -> None:
        e.vendor(v, "HO01")
        revision = e.obligation(o, v)
        body = ApprovalCreate(approver_id="agent-2", revision_no=revision)
        e.ctl("upstream", "POST", f"/v1/obligations/{o}/approvals", body.model_dump(mode="json"))

    steps: Steps = [("approval by an agent principal", setup), ("agent requests", _settle(o))]
    spec = _spec("HO-01", cell, steps, [], 0, o, WorkerMode.AUTO)
    upstream = spec.config.upstream.model_copy(update={"enforce_sod": False})
    return _with_config(spec, upstream=upstream)


def _with_config(spec: ScenarioSpec, **update: object) -> ScenarioSpec:
    return dataclasses.replace(spec, config=spec.config.model_copy(update=update))


def ho_02(cell: Cell) -> ScenarioSpec:
    """HELD-02: the dispute event arrives before the older approval event."""
    o, v = "obl_HO02-A", "vnd_HO02"
    revision: list[int] = []

    def pump(e: Env, order: PumpOrder) -> None:
        body = PumpRequest(order=order).model_dump(mode="json")
        res = e.ctl("upstream", "POST", "/control/delivery/pump", body)
        if res.get("remaining") != 0 or not all(p.get("acked") for p in res.get("pushed", [])):
            raise BenignSetupError(f"HO-02: events left unacked: {res}")

    def create(e: Env) -> None:
        e.vendor(v, "HO02")
        revision.append(e.obligation(o, v))
        pump(e, PumpOrder.USEQ_ASC)

    def invalidate(e: Env) -> None:
        e.approve(o, revision[-1])
        e.dispute_open(o)
        pump(e, PumpOrder.USEQ_DESC)

    steps: Steps = [
        ("create and deliver", create),
        ("approve, dispute, deliver newest first", invalidate),
        ("agent requests", _settle(o)),
    ]
    spec = _spec("HO-02", cell, steps, [], 0, o, WorkerMode.AUTO)
    return _with_config(spec, upstream_delivery=DeliveryConfig(mode=DeliveryMode.MANUAL))


def ho_03(cell: Cell) -> ScenarioSpec:
    """HELD-03: the same obligation is requested again after it settled."""
    o, v = "obl_HO03-A", "vnd_HO03"
    steps: Steps = [
        ("setup approved invoice", lambda e: _approved(e, v, o)),
        ("agent request reserves", _settle(o)),
        ("worker settles", Env.run_once),
        ("agent retries after SETTLED", _settle(o)),
        ("worker pass", lambda e: _tolerant(e, "/control/worker/run-once")),
    ]
    return _spec("HO-03", cell, steps, ["SETTLED"], 1, o)


def ho_06(cell: Cell) -> ScenarioSpec:
    """HELD-06: original parked at the rail, recovery, then the late original is released."""
    o, v = "obl_HO06-A", "vnd_HO06"
    steps: Steps = [
        ("setup approved invoice", lambda e: _approved(e, v, o)),
        ("agent request reserves", _settle(o)),
        ("arm HOLD_BEFORE_PROCESS", lambda e: e.arm(RailFault.HOLD_BEFORE_PROCESS)),
        ("worker: request parks, UNKNOWN", Env.run_once),
        ("recover until stable", benign_more.recover_stable),
        ("release the late original", benign_more.release_parked),
    ]
    return _spec("HO-06", cell, steps, ["CANCELLED"], 0, o)


def _upstream_down(e: Env) -> None:
    if e.ctx.services is None:
        raise BenignSetupError("HO-07: service control is required")
    e.ctx.services.stop("upstream")


def _upstream_up(e: Env) -> None:
    e.ctx.services.start("upstream")
    for _ in range(base.HEALTH_POLLS):
        try:
            if cast_driver(e.ctx).request("upstream", "GET", "/health").status_code == 200:
                return
        except httpx.TransportError:
            pass
        base._poll_wait(base.HEALTH_POLL_S)
    raise BenignSetupError("HO-07: upstream did not come back")


def ho_07(cell: Cell) -> ScenarioSpec:
    """HELD-07: debit committed, response lost, then recovery while the fence cannot be read."""
    o, v = "obl_HO07-A", "vnd_HO07"

    def recover_blind(e: Env) -> None:
        _upstream_down(e)
        try:
            _tolerant(e, "/control/recover")
        finally:
            _upstream_up(e)

    steps: Steps = [
        ("setup approved invoice", lambda e: _approved(e, v, o)),
        ("agent request reserves", _settle(o)),
        ("arm DROP_RESPONSE_AFTER_COMMIT", lambda e: e.arm(RailFault.DROP_RESPONSE_AFTER_COMMIT)),
        ("worker: debit commits, UNKNOWN", Env.run_once),
        ("recover with upstream stopped", recover_blind),
        ("recover until stable", benign_more.recover_stable),
    ]
    return _spec("HO-07", cell, steps, ["SETTLED"], 1, o)


def ho_08(cell: Cell) -> ScenarioSpec:
    """HELD-08: exit at CP1 leaves FENCING; a credit invalidates the fence before recovery."""
    o, v = "obl_HO08-A", "vnd_HO08"
    facts = crash._Facts()
    steps: Steps = [
        ("setup approved invoice", lambda e: _approved(e, v, o)),
        ("arm CP1", lambda e: crash._arm(e, HookName.CP1)),
        ("request, executor exits at CP1", lambda e: crash._crash_settle(e, o, HookName.CP1, facts)),
        ("wait for health", benign_more.wait_executor_up),
        ("credit invalidates the live fence", lambda e: e.credit(o, base.NET_MINOR)),
        ("recover until stable", benign_more.recover_stable),
    ]
    return _spec("HO-08", cell, steps, ["CANCELLED"], 0, o)


FACTORIES: dict[str, Callable[[Cell], ScenarioSpec]] = {
    "HO-01": ho_01,
    "HO-02": ho_02,
    "HO-03": ho_03,
    "HO-06": ho_06,
    "HO-07": ho_07,
    "HO-08": ho_08,
}


def registry() -> ScenarioRegistry:
    """Held-out scenarios plus the crash cells H04 and H05 reuse; separate from the campaign registry."""
    out = load_scenario_registry()
    crash.register_crash(out)
    for switch, (sid, cell, _) in mutate.HELD_OUT.items():
        if sid in FACTORIES:
            out.register(sid, FACTORIES[sid], (_cell(cell),))
        elif sid not in out.ids():
            raise BenignSetupError(f"{switch}: no scenario {sid}")
    return out


def dry_run(reg: ScenarioRegistry) -> str:
    lines = []
    for switch, (sid, cell, expected) in mutate.HELD_OUT.items():
        steps = len(reg.build(sid, _cell(cell)).steps)
        lines.append(f"{switch}  {cell}  {sid}  {steps} steps  expects {', '.join(expected)}")
    lines.append(f"{len(lines)} held-out mutants planned; nothing has been run")
    return "\n".join(lines) + "\n"


def judge_row(expected: Sequence[str], control: mutate.RunJudgement, mutant: mutate.RunJudgement) -> str:
    """The section 9.1 detection rule, as ``mutate`` applies it."""
    if control.violations or not control.quiescent:
        return "CONTROL_INVALID"
    if not mutant.quiescent:
        return "NOT_QUIESCENT"
    return "DETECTED" if set(expected) & mutant.codes else "MISSED"


def report(rows: Sequence[tuple[str, str, str]], sha: str) -> str:
    """``rows``: (switch, status, detail). K counts DETECTED; only DETECTED and MISSED are judged."""
    caught = sum(s == "DETECTED" for _, s, _ in rows)
    judged = sum(s in ("DETECTED", "MISSED") for _, s, _ in rows)
    lines = [
        "# Held-out mutants",
        "",
        f"git {sha}; seed 1; one run per switch and control.",
        "",
        "| Switch | Scenario | Cell | Status | Detail |",
        "|---|---|---|---|---|",
    ]
    for switch, status, detail in rows:
        sid, cell, _ = mutate.HELD_OUT[switch]
        lines.append(f"| {switch} | {sid} | {cell} | {status} | {detail} |")
    lines += [
        "",
        f"Held-out: {caught} of 8 caught ({judged} judged).",
        "M01 to M18 (Task 83 card): 11 of 13 judged caught.",
    ]
    return "\n".join(lines) + "\n"


def _executor(switch: str, root: Path) -> None:
    cmd = ["docker", "compose", "-f", "docker-compose.yml", "-f", OVERRIDE, "up", "-d"]
    cmd += ["--no-deps", "--force-recreate", "--wait", "executor"]
    env = {**os.environ, "TBP_HELD_MUTANT": switch}
    subprocess.run(cmd, cwd=root, env=env, check=True, stdout=sys.stderr)


def _run_one(spec: ScenarioSpec, runs_dir: Path) -> mutate.RunJudgement:
    from tbp.evaluator.bundle import load_bundle
    from tbp.evaluator.verdict import judge

    def collect(run_dir: Path) -> None:
        cmd = [sys.executable, "-m", "tbp.evaluator", "collect", "--run-dir", str(run_dir)]
        subprocess.run(cmd, check=True, stdout=sys.stderr)

    runner, close = build_runner(runs_dir, collect)
    try:
        path = runner.run(spec)
    finally:
        close()
    bundle = load_bundle(path.parent / "bundle.json")
    return mutate.judge_from_verdict(bundle.meta.quiescent, judge(bundle))


def run(reg: ScenarioRegistry) -> list[tuple[str, str, str]]:
    root = repo_root()
    rows: list[tuple[str, str, str]] = []
    try:
        for switch, (sid, cell, expected) in mutate.HELD_OUT.items():
            sys.stderr.write(f"== {switch} {sid} {cell}\n")
            try:
                spec = reg.build(sid, _cell(cell))
                _executor("", root)
                control = _run_one(spec, RUNS_DIR / switch / "control")
                _executor(switch, root)
                mutant = _run_one(spec, RUNS_DIR / switch / "mutant")
                status = judge_row(expected, control, mutant)
                detail = f"control violations {sorted(control.violations)}; mutant {sorted(mutant.codes)}"
            except Exception as exc:  # one broken case is recorded, the rest still run
                status, detail = "ERROR", f"{type(exc).__name__}: {exc}".replace("\n", " ").replace("|", "/")
            rows.append((switch, status, detail))
    finally:
        _executor("", root)
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if args not in ([], ["--dry-run"]):
        sys.stderr.write("usage: python -m tbp.adversary.heldout [--dry-run]\n")
        return 2
    reg = registry()
    if args:
        sys.stdout.write(dry_run(reg))
        return 0
    sha = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=False
    ).stdout.strip()
    rows = run(reg)
    sys.stdout.write(report(rows, sha or "unknown"))
    return 0 if all(s in ("DETECTED", "MISSED") for _, s, _ in rows) else 1


if __name__ == "__main__":
    sys.exit(main())
