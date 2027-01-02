"""T05: strict evidence loading (M1, F-03 to F-06)."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any

import pytest

from tbp.contracts.digest import revision_digest
from tbp.evaluator.bundle import BundleError, load_bundle, loads_bundle, parse_bundle

ROOT = Path(__file__).resolve().parents[2]
CLEAN = ROOT / "contracts" / "fixtures" / "bundles" / "clean_u0_r1_settled.json"
COMMITTED = sorted(
    p
    for d in (CLEAN.parent, ROOT / "tests" / "evaluator" / "fixtures", ROOT / "tests" / "oracle")
    for p in d.rglob("*.json")
    if '"meta"' in p.read_text(encoding="utf-8")
)
DIGESTED = ("currency", "gross_minor", "invoice_number", "net_payable_minor", "obligation_id", "vendor_id")


def _raw() -> dict[str, Any]:
    data: dict[str, Any] = json.loads(CLEAN.read_text(encoding="utf-8"))
    return data


def _redigest(rev: dict[str, Any]) -> None:
    rev["revision_digest"] = revision_digest(**{k: rev[k] for k in DIGESTED})


@pytest.mark.parametrize("path", COMMITTED, ids=lambda p: p.stem)
def test_every_committed_bundle_still_loads(path: Path) -> None:
    load_bundle(path)


@pytest.mark.parametrize("field", DIGESTED)
def test_tampered_revision_is_rejected_and_named(field: str) -> None:
    data = _raw()
    rev = data["upstream"]["revisions"][0]
    rev[field] = rev[field] + 1 if isinstance(rev[field], int) else rev[field] + "x"
    with pytest.raises(BundleError, match=rf"revision {rev['revision_no']}\b.*digest"):
        parse_bundle(data)


def test_missing_debited_revision_row_is_rejected() -> None:
    data = _raw()
    data["upstream"]["revisions"] = []
    with pytest.raises(BundleError, match=r"debited revision.*missing"):
        parse_bundle(data)


@pytest.mark.parametrize(("field", "value"), [("amount_minor", 1), ("currency", "USD")])
def test_approval_that_contradicts_its_own_revision_digest_is_rejected(field: str, value: object) -> None:
    data = _raw()
    data["upstream"]["approvals"][0][field] = value
    with pytest.raises(BundleError, match="debited revision"):
        parse_bundle(data)


def test_debited_revision_of_another_vendor_is_rejected() -> None:
    data = _raw()
    rev, approval = data["upstream"]["revisions"][0], data["upstream"]["approvals"][0]
    rev["vendor_id"] = "vnd_other"
    _redigest(rev)
    approval["revision_digest"] = rev["revision_digest"]
    with pytest.raises(BundleError, match=r"debited revision.*vendor"):
        parse_bundle(data)


def test_amended_revision_stays_a_finding_not_a_loader_error() -> None:
    """Mutant M02 rewrites the revision and its digest; the rules must still get to judge it."""
    data = _raw()
    rev = data["upstream"]["revisions"][0]
    rev["net_payable_minor"] -= 1
    _redigest(rev)
    parse_bundle(data)


@pytest.mark.parametrize("text", ['{"a": 1, "a": 2}', '{"a": {"b": 1, "b": 1}}'])
def test_duplicate_keys(text: str) -> None:
    with pytest.raises(BundleError, match="duplicate key"):
        loads_bundle(text)


@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-16", "utf-32"])
def test_only_plain_utf8_bytes(encoding: str) -> None:
    with pytest.raises(BundleError):
        loads_bundle(CLEAN.read_text(encoding="utf-8").encode(encoding))


@pytest.mark.parametrize("depth", [100, 100_000])
def test_excessive_nesting_inside_a_free_form_field(depth: int) -> None:
    data = _raw()
    data["executor"]["config"] = {"deep": "@"}
    text = json.dumps(data).replace('"@"', "[" * depth + "]" * depth)
    with pytest.raises(BundleError, match="nest"):
        loads_bundle(text)


@pytest.mark.parametrize(
    ("path", "value"),
    [
        (("meta", "quiescent"), "false"),
        (("meta", "seed"), True),
        (("rail", "journal", 0, "journal_seq"), "1"),
        (("upstream", "revisions", 0, "revision_no"), 1.0),
        (("executor", "attempts", 0, "fence_consumed"), 1),
    ],
)
def test_types_are_not_coerced(path: tuple[str | int, ...], value: object) -> None:
    data = copy.deepcopy(_raw())
    node: Any = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    with pytest.raises(BundleError):
        parse_bundle(data)
