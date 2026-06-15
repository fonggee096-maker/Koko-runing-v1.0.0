from __future__ import annotations

from datetime import date
from typing import Any

from koko_acceptance_gate import USER_TEST_20260613_SCENARIO, evaluate_acceptance_gate


def evaluate_user_test_selection_gate(
    source: dict[str, Any],
    supplier: dict[str, Any] | None = None,
    *,
    exact_same_product_gate: dict[str, Any] | None = None,
    pricing: dict[str, Any] | None = None,
    temu_competition_count: Any = None,
    today: date | None = None,
) -> dict[str, Any]:
    return evaluate_acceptance_gate(
        source=source,
        supplier=supplier,
        decision={"exact_same_product_gate": exact_same_product_gate or {}, "pricing": pricing or {}},
        scenario=USER_TEST_20260613_SCENARIO,
        context={"temu_competition_count": temu_competition_count},
        **({"today": today} if today else {}),
    )
