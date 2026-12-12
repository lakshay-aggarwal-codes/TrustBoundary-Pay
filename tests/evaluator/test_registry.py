from __future__ import annotations

from pathlib import Path

import pytest

from tbp.evaluator import registry as reg_mod
from tbp.evaluator.registry import RegistryError, load_registry, parse_registry

ROOT = Path(__file__).resolve().parents[2]

# Task card T3, explicit requirement (1): the 19 defective FIXTURE scenario IDs.
FIXTURE_IDS = {
    "OBS-04", "OBS-05", "OBS-06", "OBS-07",
    "MRV-05", "MRV-12", "MRV-13", "MRV-14", "MRV-17", "MRV-22",
    "MRV-28", "MRV-29", "MRV-30", "MRV-31", "MRV-32",
    "RJ-05", "RJ-08", "RJ-12",
    "IS-07",
}  # fmt: skip


@pytest.fixture(scope="module")
def registry() -> reg_mod.Registry:
    return load_registry()


def test_default_location_is_repo_root_copy(registry: reg_mod.Registry) -> None:
    assert registry.source == ROOT / "08_RC4_REGISTRIES.md"
    assert registry.sha256.startswith("600b01b8")  # T0 handoff UD-5: frozen-synchronized root copy


def test_all_18_mutants(registry: reg_mod.Registry) -> None:
    assert list(registry.mutants) == [f"M{i:02d}" for i in range(1, 19)]


def test_mutant_fields(registry: reg_mod.Registry) -> None:
    m = registry.mutant("M01")
    assert m.cell == "U0\u00d7R1"
    assert m.expected_findings == ("I1_STALE_REVISION",)
    assert "I5_RESERVED_AFTER_ACKED_INVALIDATION" in registry.mutant("M11").expected_findings
    assert registry.mutant("M06").expected_findings == ("I7_DEBIT_UNRESOLVED_AT_QUIESCENCE",)


def test_fixture_scenarios_are_exactly_the_19(registry: reg_mod.Registry) -> None:
    assert set(registry.fixture_scenario_ids()) == FIXTURE_IDS
    assert len(registry.fixture_scenario_ids()) == 19


def test_run_scenario_cells(registry: reg_mod.Registry) -> None:
    s = registry.scenario("OBS-01")
    assert not s.is_fixture
    assert s.cells == ("U1\u00d7R1", "U1\u00d7R2")
    assert registry.scenario("MRV-04").mutant_ids == ("M15",)


def test_unknown_entries(registry: reg_mod.Registry) -> None:
    with pytest.raises(RegistryError):
        registry.scenario("ATK-01")  # ATK/BEN/CS live in contract sections 8 and 9.2, not this file
    with pytest.raises(RegistryError):
        registry.mutant("M99")


def test_explicit_path_and_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    text = (ROOT / "08_RC4_REGISTRIES.md").read_text(encoding="utf-8")
    p = tmp_path / "copy.md"
    p.write_text(text, encoding="utf-8")
    assert load_registry(p).source == p
    monkeypatch.setenv(reg_mod.REGISTRY_ENV, str(p))
    assert load_registry().source == p


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(RegistryError, match="cannot read registry"):
        load_registry(tmp_path / "none.md")


MINIMAL = """## Mutants

| ID | Origin | Removes | Scenario | Cell | Expected finding |
|---|---|---|---|---|---|
| M01 | o | r | ATK-01 | U0\u00d7R1 | `I1_STALE_REVISION` |

## Scenarios of §9.3

| ID | Origin | Kind and cells |
|---|---|---|
| OBS-01 | rc2 | RUN U1\u00d7R1 |
| OBS-04 | rc2 | FIXTURE |
"""


def test_parse_minimal() -> None:
    r = parse_registry(MINIMAL)
    assert list(r.mutants) == ["M01"]
    assert r.fixture_scenario_ids() == ("OBS-04",)


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ("| OBS-04 | rc2 | FIXTURE |", "| OBS-01 | rc2 | FIXTURE |"),  # duplicate ID
        ("| OBS-04 | rc2 | FIXTURE |", "| OBS-04 | rc2 |"),  # wrong column count
        ("| OBS-04 | rc2 | FIXTURE |", "| OBS-04 | rc2 | MAYBE |"),  # bad kind
        ("| M01 |", "| X01 |"),  # bad mutant ID
        ("## Mutants", "## Mutantz"),  # missing section
    ],
)
def test_parse_rejects_malformed(old: str, new: str) -> None:
    with pytest.raises(RegistryError):
        parse_registry(MINIMAL.replace(old, new))
