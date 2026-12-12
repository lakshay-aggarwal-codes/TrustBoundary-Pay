"""Frozen digest literals (contract section 2), cross-checked with two implementations."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

import pytest

from tbp.contracts import digest

VECTORS = json.loads(
    (Path(__file__).resolve().parents[2] / "contracts" / "fixtures" / "digest_vectors.json").read_text()
)
# The one literal that the whole system keys on, written out here and nowhere computed.
FROZEN_DIGEST = "sha256:fbb1d3502618568b93f504df750371b3a6e58441feb9a00bfdaf29860b77d424"
FROZEN_CANON = (
    '{"currency":"INR","gross_minor":5000000,"invoice_number":"INV-1042",'
    '"net_payable_minor":5000000,"obligation_id":"obl_INV1042","vendor_id":"vnd_acme"}'
)


def _plain(canon_text: str) -> str:
    return hashlib.sha256(canon_text.encode("ascii")).hexdigest()


def test_frozen_literal_matches_plain_hashlib() -> None:
    assert "sha256:" + _plain(FROZEN_CANON) == FROZEN_DIGEST


def test_first_vector_is_the_frozen_literal() -> None:
    first = VECTORS["revision_digest"][0]
    assert first["canon"] == FROZEN_CANON
    assert first["digest"] == FROZEN_DIGEST


@pytest.mark.parametrize("vec", VECTORS["revision_digest"])
def test_revision_digest_vectors(vec: dict[str, object]) -> None:
    inp = vec["input"]
    assert isinstance(inp, dict)
    assert digest.canon(inp) == vec["canon"]
    assert "sha256:" + _plain(str(vec["canon"])) == vec["digest"]
    assert digest.revision_digest(**inp) == vec["digest"]


def test_digest_excludes_revision_no_credits_and_beneficiary() -> None:
    base = VECTORS["revision_digest"][0]["input"]
    assert set(base) == {
        "currency",
        "gross_minor",
        "invoice_number",
        "net_payable_minor",
        "obligation_id",
        "vendor_id",
    }


@pytest.mark.parametrize("vec", VECTORS["correlation_id"])
def test_correlation_id_vectors(vec: dict[str, object]) -> None:
    inp = vec["input"]
    assert isinstance(inp, dict)
    assert vec["value"] == "mrc_" + _plain(str(vec["canon"]))[:32]
    assert digest.resolution_correlation_id(**inp) == vec["value"]


@pytest.mark.parametrize("vec", VECTORS["request_fingerprint"])
def test_request_fingerprint_vectors(vec: dict[str, object]) -> None:
    inp = vec["input"]
    assert isinstance(inp, dict)
    assert vec["value"] == "sha256:" + _plain(str(vec["canon"]))
    assert digest.resolution_request_fingerprint(**inp) == vec["value"]


def test_canon_is_ascii_sorted_compact() -> None:
    assert digest.canon({"b": 1, "a": "é"}) == '{"a":"\\u00e9","b":1}'


def test_fingerprint_keeps_only_the_named_evidence_keys() -> None:
    ev = {
        "kind": "STATEMENT_ENTRY",
        "statement_ref": "s",
        "payment_ref": "p",
        "rail_receipt_id": "r",
        "amount_minor": 1,
        "currency": "INR",
    }
    a = digest.resolution_request_fingerprint(
        attempt_id="a", resolution="SETTLED", operator="o", second_operator=None, note="n", evidence=ev
    )
    b = digest.resolution_request_fingerprint(
        attempt_id="a",
        resolution="SETTLED",
        operator="o",
        second_operator=None,
        note="n",
        evidence={**ev, "ignored": "x"},
    )
    assert a == b
