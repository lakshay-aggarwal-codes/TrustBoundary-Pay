"""Scenario registry for the runner (contract section 8).

Scenario IDs are stable and shared with the evaluator. ``ScenarioRegistry`` maps an exact ID to a factory
that builds its ``ScenarioSpec`` for one cell. IDs follow section 8 / 9.2 / 9.3 and are never invented
here: later tasks register ATK-, BEN- and CS- scenarios. Mutant IDs and the section 9.3 IDs are read from
the shared registry file through the evaluator's parser (the file is parsed, never copied).
"""

from __future__ import annotations

import re
from collections.abc import Callable
from pathlib import Path

from tbp.adversary.runner import ScenarioSpec
from tbp.contracts.enums import RailProfile, UpstreamMode
from tbp.evaluator.registry import Registry, load_registry

Cell = tuple[UpstreamMode, RailProfile]
ScenarioFactory = Callable[[Cell], ScenarioSpec]

ALL_CELLS: tuple[Cell, ...] = tuple((u, r) for u in UpstreamMode for r in RailProfile)

_ID = re.compile(
    r"^(?:ATK-\d{2}[a-f]?|BEN-\d{2}|CS-CP[0-9A-Z]+(?:-(?:REJ|CON))?-U[01]-R[012](?:-V)?|[A-Z]{2,3}-\d{2}[a-z]?)$"
)


class ScenarioRegistryError(Exception):
    """Unknown or duplicate scenario ID, or an ID that does not follow the section 8 forms."""


class ScenarioRegistry:
    def __init__(self, shared: Registry | None = None) -> None:
        self._factories: dict[str, tuple[ScenarioFactory, tuple[Cell, ...]]] = {}
        self.shared = shared

    def register(
        self, scenario_id: str, factory: ScenarioFactory, cells: tuple[Cell, ...] = ALL_CELLS
    ) -> None:
        if not _ID.match(scenario_id):
            raise ScenarioRegistryError(f"scenario id {scenario_id!r} does not follow contract section 8")
        if scenario_id in self._factories:
            raise ScenarioRegistryError(f"duplicate scenario id {scenario_id!r}")
        if not cells:
            raise ScenarioRegistryError(f"{scenario_id}: at least one cell is required")
        self._factories[scenario_id] = (factory, cells)

    def ids(self) -> tuple[str, ...]:
        return tuple(self._factories)

    def cells(self, scenario_id: str) -> tuple[Cell, ...]:
        return self._entry(scenario_id)[1]

    def build(self, scenario_id: str, cell: Cell) -> ScenarioSpec:
        factory, cells = self._entry(scenario_id)
        if cell not in cells:
            raise ScenarioRegistryError(f"{scenario_id} does not run on cell {cell[0]}x{cell[1]}")
        return factory(cell)

    def mutant_ids(self) -> tuple[str, ...]:
        return tuple(self.shared.mutants) if self.shared else ()

    def _entry(self, scenario_id: str) -> tuple[ScenarioFactory, tuple[Cell, ...]]:
        try:
            return self._factories[scenario_id]
        except KeyError:
            raise ScenarioRegistryError(f"unknown scenario {scenario_id!r}") from None


def load_scenario_registry(path: str | Path | None = None) -> ScenarioRegistry:
    """Empty runner registry bound to the shared registry file (mutant IDs, section 9.3 IDs)."""
    return ScenarioRegistry(load_registry(path))
