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


def test_functional_product_profile_passes_specific_training_product():
    module = load_live_module()
    source = {
        "title": "Adjustable Weighted Vest for Strength Training and Running",
        "category": "Strength Training Weight Vests",
        "source_metrics": {},
    }

    module.apply_functional_product_profile(source)

    metrics = source["source_metrics"]
    assert metrics["functional_use_case_status"] == "pass"
    assert metrics["common_generic_risk"] == "low"
    assert "training load equipment" in metrics["functional_use_case_reason"]


def test_functional_product_profile_rejects_ordinary_waist_pack():
    module = load_live_module()
    source = {
        "title": "Nylon Everywhere Belt Bag for Women Crossbody Fanny Pack",
        "category": "Fashion Waist Packs",
        "source_metrics": {"category_major": "Clothing, Shoes & Jewelry"},
    }

    module.apply_functional_product_profile(source)

    metrics = source["source_metrics"]
    assert metrics["functional_use_case_status"] == "reject"
    assert metrics["common_generic_risk"] == "high"
    assert "ordinary bag" in metrics["functional_use_case_reason"]


def test_functional_product_profile_classifies_garden_hose_as_watering_utility():
    module = load_live_module()
    source = {
        "title": "Flexzilla Garden Hose 5/8 in. x 50 ft., Lightweight All-Weather Water Hose",
        "category": "Garden Hoses",
        "source_metrics": {},
    }

    module.apply_functional_product_profile(source)
    identity = module.infer_identity_fingerprint(source)

    metrics = source["source_metrics"]
    assert metrics["functional_use_case_status"] == "pass"
    assert "garden watering utility" in metrics["functional_use_case_reason"]
    assert identity["product_type"] == "garden hose"


def test_identity_fingerprint_does_not_default_unknown_products_to_running_accessory():
    module = load_live_module()

    source_identity = module.infer_identity_fingerprint({"title": "Universal household tool organizer"})
    supplier_identity = module.infer_supplier_identity({"title": "跨境新款garden hose guide 园林软管支架花园浇水导向支撑水管架"})

    assert source_identity["product_type"] == "functional product pending category confirmation"
    assert supplier_identity["product_type"] == "garden hose storage/support accessory"
