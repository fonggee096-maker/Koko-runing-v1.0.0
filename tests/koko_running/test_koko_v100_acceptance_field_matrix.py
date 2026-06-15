from __future__ import annotations

import importlib.util
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
LIVE_PATH = PACKAGE_DIR / "koko_v100_live_value_loop.py"


def load_live_module():
    if str(PACKAGE_DIR) not in sys.path:
        sys.path.insert(0, str(PACKAGE_DIR))
    spec = importlib.util.spec_from_file_location("koko_v100_live_value_loop", LIVE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


def test_acceptance_field_matrix_flattens_criteria_with_evidence():
    module = load_live_module()
    decisions = [
        {
            "source_platform": "amazon",
            "source_product_id": "B0TEST",
            "supplier_candidate_id": "1688TEST",
            "decision": "reject",
            "acceptance_gates": {
                "scenario": {
                    "criteria": {
                        "monthly_sales_600_3000": {
                            "status": "pass",
                            "reason": "value is inside required range",
                            "evidence": {"value": 850.0},
                        },
                        "variant_count_le_3": {
                            "status": "reject",
                            "reason": "value is above maximum 3",
                            "evidence": {"value": 28.0},
                        },
                    }
                }
            },
        },
        {
            "source_platform": "temu",
            "source_product_id": "temu-1",
            "acceptance_gates": {},
        },
    ]

    rows = module.build_acceptance_field_matrix(decisions)

    assert len(rows) == 2
    assert rows[0]["criterion_id"] == "monthly_sales_600_3000"
    assert rows[0]["evidence"] == {"value": 850.0}
    assert rows[1]["criterion_id"] == "variant_count_le_3"
    assert rows[1]["status"] == "reject"
    assert rows[1]["evidence"] == {"value": 28.0}
