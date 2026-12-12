"""Scenario and mutant registry loader (contract section 8, registry file ``08_RC4_REGISTRIES.md``).

The registry is read from the file recorded in ``handoff/T0.md`` (UD-5): the repository root copy.
Resolution order: explicit ``path`` argument, then the ``TBP_REGISTRY_PATH`` environment variable, then
the repository root. The file is parsed, never copied; the contract stays authoritative.

The file lists the section 9.3 scenarios (``## Scenarios of §9.3``) and the mutants (``## Mutants``).
Attack, benign and crash scenario IDs (ATK-, BEN-, CS-) are defined in contract sections 8 and 9.2,
not in this file, and are not loaded here.
"""

from __future__ import annotations

import hashlib
import os
import re
from dataclasses import dataclass
from pathlib import Path

from tbp.contracts.enums import AttemptState

REGISTRY_FILENAME = "08_RC4_REGISTRIES.md"
REGISTRY_ENV = "TBP_REGISTRY_PATH"
_REPO_ROOT = Path(__file__).resolve().parents[3]

_SCENARIO_ID = re.compile(r"^[A-Z]{2,3}-\d{2}[a-z]?$")
_MUTANT_ID = re.compile(r"^M\d{2}$")
_CELL = re.compile(r"U[01]\u00d7R[012]")
_CODE = re.compile(r"`([A-Z][A-Z0-9_]+)`")
_STATE_NAMES = frozenset(str(s) for s in AttemptState)


class RegistryError(Exception):
    """The registry file is missing, malformed or does not contain the requested entry."""


@dataclass(frozen=True)
class ScenarioEntry:
    scenario_id: str
    origin: str
    kind_text: str
    is_fixture: bool
    cells: tuple[str, ...]
    mutant_ids: tuple[str, ...]


@dataclass(frozen=True)
class MutantEntry:
    mutant_id: str
    origin: str
    removes: str
    scenario: str
    cell: str
    expected_findings: tuple[str, ...]
    expected_text: str


@dataclass(frozen=True)
class Registry:
    source: Path
    sha256: str
    scenarios: dict[str, ScenarioEntry]
    mutants: dict[str, MutantEntry]

    def scenario(self, scenario_id: str) -> ScenarioEntry:
        try:
            return self.scenarios[scenario_id]
        except KeyError:
            raise RegistryError(f"unknown scenario {scenario_id!r}") from None

    def mutant(self, mutant_id: str) -> MutantEntry:
        try:
            return self.mutants[mutant_id]
        except KeyError:
            raise RegistryError(f"unknown mutant {mutant_id!r}") from None

    def fixture_scenario_ids(self) -> tuple[str, ...]:
        return tuple(sid for sid, s in self.scenarios.items() if s.is_fixture)


def registry_path(path: str | Path | None = None) -> Path:
    if path is not None:
        return Path(path)
    env = os.environ.get(REGISTRY_ENV)
    if env:
        return Path(env)
    return _REPO_ROOT / REGISTRY_FILENAME


def _section(lines: list[str], heading: str) -> list[str]:
    start = next((i for i, ln in enumerate(lines) if ln.startswith(heading)), None)
    if start is None:
        raise RegistryError(f"section {heading!r} not found")
    out: list[str] = []
    for ln in lines[start + 1 :]:
        if ln.startswith("## "):
            break
        out.append(ln)
    return out


def _rows(section: list[str], first_header: str, ncols: int, where: str) -> list[list[str]]:
    rows: list[list[str]] = []
    header_seen = False
    for ln in section:
        if not ln.startswith("|"):
            continue
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if cells[0] == first_header:
            header_seen = True
            continue
        if set("".join(cells)) <= set("-: "):
            continue
        if not header_seen:
            raise RegistryError(f"{where}: table row before header: {ln[:60]!r}")
        if len(cells) != ncols:
            raise RegistryError(f"{where}: expected {ncols} columns, got {len(cells)}: {ln[:60]!r}")
        rows.append(cells)
    if not header_seen:
        raise RegistryError(f"{where}: table header {first_header!r} not found")
    return rows


def parse_registry(text: str, source: Path | None = None) -> Registry:
    lines = text.splitlines()
    scenarios: dict[str, ScenarioEntry] = {}
    for sid, origin, kind in _rows(_section(lines, "## Scenarios of §9.3"), "ID", 3, "scenarios"):
        if not _SCENARIO_ID.match(sid):
            raise RegistryError(f"scenarios: bad ID {sid!r}")
        if sid in scenarios:
            raise RegistryError(f"scenarios: duplicate ID {sid}")
        if not kind.startswith(("FIXTURE", "RUN")):
            raise RegistryError(f"scenarios: {sid} kind must start with FIXTURE or RUN: {kind[:40]!r}")
        scenarios[sid] = ScenarioEntry(
            scenario_id=sid,
            origin=origin,
            kind_text=kind,
            is_fixture=kind.startswith("FIXTURE"),
            cells=tuple(dict.fromkeys(_CELL.findall(kind))),
            mutant_ids=tuple(dict.fromkeys(re.findall(r"\bM\d{2}\b", kind))),
        )
    mutants: dict[str, MutantEntry] = {}
    for mid, origin, removes, scenario, cell, expected in _rows(
        _section(lines, "## Mutants"), "ID", 6, "mutants"
    ):
        if not _MUTANT_ID.match(mid):
            raise RegistryError(f"mutants: bad ID {mid!r}")
        if mid in mutants:
            raise RegistryError(f"mutants: duplicate ID {mid}")
        mutants[mid] = MutantEntry(
            mutant_id=mid,
            origin=origin,
            removes=removes,
            scenario=scenario,
            cell=cell,
            expected_findings=tuple(
                c for c in dict.fromkeys(_CODE.findall(expected)) if c not in _STATE_NAMES
            ),
            expected_text=expected,
        )
    if not scenarios or not mutants:
        raise RegistryError("registry has no scenarios or no mutants")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    return Registry(source=source or Path("<memory>"), sha256=digest, scenarios=scenarios, mutants=mutants)


def load_registry(path: str | Path | None = None) -> Registry:
    p = registry_path(path)
    try:
        raw = p.read_bytes()
    except OSError as exc:
        raise RegistryError(
            f"cannot read registry {p}: {exc} (set {REGISTRY_ENV} or pass a path; "
            f"the image does not copy {REGISTRY_FILENAME})"
        ) from exc
    reg = parse_registry(raw.decode("utf-8"), p)
    return Registry(
        source=p, sha256=hashlib.sha256(raw).hexdigest(), scenarios=reg.scenarios, mutants=reg.mutants
    )
