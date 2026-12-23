"""An amount the bigint columns cannot hold is INVALID_AMOUNT, not a 500."""

from __future__ import annotations

import pytest

from tbp.contracts.errors import ContractError
from tbp.upstream.admin import _require_amounts


@pytest.mark.parametrize("amount", [2**63, 2**64, 10**30])
def test_amount_above_bigint_is_refused(amount: int) -> None:
    with pytest.raises(ContractError) as caught:
        _require_amounts(amount, amount)
    assert caught.value.code == "INVALID_AMOUNT"


def test_largest_storable_amount_is_accepted() -> None:
    _require_amounts(2**63 - 1, 2**63 - 1)
