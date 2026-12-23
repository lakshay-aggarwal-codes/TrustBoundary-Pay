"""Task 96d (finding F-71-01): the revision digest refuses values of a type the contract does not name."""

from __future__ import annotations

from typing import Any

import pytest

from tbp.contracts.digest import revision_digest

GOOD: dict[str, Any] = dict(
    currency="INR",
    gross_minor=5000000,
    invoice_number="INV-1042",
    net_payable_minor=5000000,
    obligation_id="obl_INV1042",
    vendor_id="vnd_acme",
)


@pytest.mark.parametrize("field", ["gross_minor", "net_payable_minor"])
@pytest.mark.parametrize("bad", [100.0, 1e2, "100", "100.50", True, False, None, b"100"])
def test_money_must_be_an_int(field: str, bad: Any) -> None:
    with pytest.raises(TypeError, match=field):
        revision_digest(**{**GOOD, field: bad})


@pytest.mark.parametrize("field", ["currency", "invoice_number", "obligation_id", "vendor_id"])
@pytest.mark.parametrize("bad", [None, 1, 1.5, b"x", ["x"]])
def test_text_must_be_a_str(field: str, bad: Any) -> None:
    with pytest.raises(TypeError, match=field):
        revision_digest(**{**GOOD, field: bad})


@pytest.mark.parametrize("amount", [0, 1, -1, 2**63, 2**64, 10**30])
def test_any_int_is_still_digested(amount: int) -> None:
    assert revision_digest(**{**GOOD, "gross_minor": amount}).startswith("sha256:")
