from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from tbp.contracts.models import EvidenceBundle
from tbp.evaluator.bundle import BundleError, load_bundle, load_bundle_dir, loads_bundle, parse_bundle

ROOT = Path(__file__).resolve().parents[2]
CLEAN_DIR = ROOT / "contracts" / "fixtures" / "bundles"
CLEAN = sorted(CLEAN_DIR.glob("*.json"))


def _raw(name: str = "clean_u0_r1_settled.json") -> dict:
    return json.loads((CLEAN_DIR / name).read_text(encoding="utf-8"))


def test_clean_fixtures_present() -> None:
    assert [p.name for p in CLEAN] == ["clean_u0_r1_settled.json", "clean_u1_r2_settled.json"]


@pytest.mark.parametrize("path", CLEAN, ids=lambda p: p.name)
def test_clean_bundle_loads(path: Path) -> None:
    b = load_bundle(path)
    assert isinstance(b, EvidenceBundle)
    assert b.meta.contract == "v1"
    assert b.meta.quiescent is True
    assert b.scenario.manifest.scenario_id == b.meta.scenario_id


def test_load_dir_returns_sorted_stems() -> None:
    out = load_bundle_dir(CLEAN_DIR)
    assert list(out) == ["clean_u0_r1_settled", "clean_u1_r2_settled"]


def test_load_dir_not_a_directory() -> None:
    with pytest.raises(BundleError):
        load_bundle_dir(CLEAN_DIR / "nope")


def test_missing_file() -> None:
    with pytest.raises(BundleError, match="cannot read"):
        load_bundle(CLEAN_DIR / "absent.json")


def test_invalid_json() -> None:
    with pytest.raises(BundleError, match="not valid JSON"):
        loads_bundle("{not json")


def test_invalid_utf8() -> None:
    with pytest.raises(BundleError, match="not valid JSON"):
        loads_bundle(b"\xff\xfe\x00")


@pytest.mark.parametrize("text", ["[]", '"x"', "null", "3"])
def test_root_must_be_object(text: str) -> None:
    with pytest.raises(BundleError, match="JSON object"):
        loads_bundle(text)


def test_nan_rejected() -> None:
    text = json.dumps(_raw()).replace('"seed": ', '"seed": NaN, "x": ', 1)
    with pytest.raises(BundleError):
        loads_bundle(text)


def test_missing_section_reports_path() -> None:
    d = _raw()
    del d["rail"]
    with pytest.raises(BundleError) as ei:
        parse_bundle(d)
    assert any(p.startswith("rail") for p in ei.value.problems)


def test_unknown_root_field_rejected() -> None:
    d = _raw()
    d["extra"] = 1
    with pytest.raises(BundleError):
        parse_bundle(d)


def test_unknown_row_column_rejected() -> None:
    d = _raw()
    section = next(k for k, v in d["upstream"].items() if v)
    d["upstream"][section][0]["surprise"] = 1
    with pytest.raises(BundleError) as ei:
        parse_bundle(d)
    assert any("surprise" in p for p in ei.value.problems)


def test_wrong_contract_version_rejected() -> None:
    d = _raw()
    d["meta"]["contract"] = "v2"
    with pytest.raises(BundleError):
        parse_bundle(d)


def test_bad_enum_rejected() -> None:
    d = _raw()
    d["meta"]["rail_profile"] = "R9"
    with pytest.raises(BundleError):
        parse_bundle(d)


def test_float_money_rejected() -> None:
    d = _raw()
    rows = d["rail"]["journal"]
    assert rows
    rows[0]["amount_minor"] = 10.5
    with pytest.raises(BundleError):
        parse_bundle(d)


def test_parse_does_not_mutate_input() -> None:
    d = _raw()
    before = copy.deepcopy(d)
    parse_bundle(d)
    assert d == before


def test_file_error_names_path(tmp_path: Path) -> None:
    p = tmp_path / "bad.json"
    p.write_text("{}", encoding="utf-8")
    with pytest.raises(BundleError, match=r"bad\.json"):
        load_bundle(p)
