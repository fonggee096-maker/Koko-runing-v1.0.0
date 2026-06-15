from __future__ import annotations

import importlib.util
import json
import re
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
IMPL_DIR = ROOT / "docs" / "koko-running" / "p0-implementation"
MODULE_PATH = IMPL_DIR / "koko_p0_dry_run.py"
ADAPTER_PATH = IMPL_DIR / "sorftime_adapter_p0.py"
VISUAL_MODULE_PATH = IMPL_DIR / "visual_product_match_p0.py"
LIVE_RESULT_PATH = IMPL_DIR / "sorftime_live_probe_result.json"
LIVE_REPORT_PATH = IMPL_DIR / "sorftime_live_probe_report.md"
VISUAL_RESULT_PATH = IMPL_DIR / "visual_product_match_result.json"
VISUAL_REPORT_PATH = IMPL_DIR / "visual_product_match_report.md"
VISUAL_CONTACT_SHEET_PATH = IMPL_DIR / "visual_contact_sheet.jpg"
SENSITIVE_PATTERNS = [
    re.compile("bear" + r"er\s+", re.IGNORECASE),
    re.compile("author" + r"ization:", re.IGNORECASE),
    re.compile("api[_-]?" + r"key\s*[:=]", re.IGNORECASE),
    re.compile("tok" + r"en\s*[:=]", re.IGNORECASE),
    re.compile("coo" + r"kie\s*[:=]", re.IGNORECASE),
    re.compile("ynm5eedat0u1cc9g" + "dzdwr09dmgr5zz09", re.IGNORECASE),
]


def load_module():
    spec = importlib.util.spec_from_file_location("koko_p0_dry_run", MODULE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_adapter():
    if str(IMPL_DIR) not in sys.path:
        sys.path.insert(0, str(IMPL_DIR))
    spec = importlib.util.spec_from_file_location("sorftime_adapter_p0", ADAPTER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_visual_module():
    spec = importlib.util.spec_from_file_location("visual_product_match_p0", VISUAL_MODULE_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules["visual_product_match_p0"] = module
    spec.loader.exec_module(module)
    return module


def test_required_json_files_are_valid():
    for path in [
        IMPL_DIR / "static_parameter_models.json",
        IMPL_DIR / "sorftime_mcp_discovery.json",
    ]:
        json.loads(path.read_text(encoding="utf-8"))


def test_sorftime_discovery_connected_with_tools():
    data = json.loads((IMPL_DIR / "sorftime_mcp_discovery.json").read_text(encoding="utf-8"))
    assert data["status"] == "connected"
    assert data["transport"] == "streamable_http"
    assert data["tool_count"] >= 1
    assert len(data["tools"]) >= 1


def test_required_sorftime_tools_resolve_with_product_search_fallback():
    adapter = load_adapter()
    tools = adapter.resolve_tools(adapter.load_discovery())
    assert tools["amazon_search"]["name"] in {"product_search", "potential_product"}
    assert tools["amazon_detail"]["name"] == "product_detail"
    assert tools["supplier_match"]["name"] == "ali1688_similar_product"
    assert tools["temu_search"]["name"] == "temu_product_search"
    assert tools["temu_detail"]["name"] == "temu_product_request"


def test_static_parameter_models_migrated_with_unsupported_filters():
    data = json.loads((IMPL_DIR / "static_parameter_models.json").read_text(encoding="utf-8"))
    assert data["migration_status"] == "confirmed"
    assert [model["model_id"] for model in data["models"]] == [
        "high_growth",
        "blue_ocean",
        "trend_new",
        "trend_growth",
        "stable_hot",
    ]
    for model in data["models"]:
        assert model["filters"]
        assert model["unsupported_filters"]
        assert set(model["unsupported_filters"]).issubset(set(model["filters"]))


def test_temu_high_score_is_reference_only_and_not_queued():
    module = load_module()
    sources, suppliers = module.fixture_data()
    temu = next(source for source in sources if source["source_platform"] == "temu")
    supplier = next(item for item in suppliers if item["source_product_id"] == temu["source_product_id"])
    decision = module.decide(temu, supplier)
    assert supplier["match_score"] == 0.99
    assert decision["listing_policy"] == "reference_only"
    assert decision["listing_allowed"] is False
    assert decision["collection_eligibility"] == "not_eligible"
    assert decision["decision"] != "pass"
    queue = module.build_dianxiaomi_queue([module.apply_source_policy(temu)], [decision], [supplier])
    assert queue["queue"] == []
    assert "Only Amazon" in queue["rejected"][0]["reason"]


def test_dianxiaomi_queue_only_accepts_amazon_pass_eligible():
    module = load_module()
    result = module.run_dry_run()
    queue = result["queue"]["queue"]
    assert len(queue) == 1
    assert queue[0]["source_product_id"] == "amazon-run-001"
    assert queue[0]["source_platform"] == "amazon"
    decisions = {item["source_product_id"]: item for item in result["decisions"]}
    assert decisions["amazon-run-001"]["decision"] == "pass"
    assert decisions["amazon-run-002"]["decision"] == "review"
    assert decisions["amazon-run-003"]["decision"] == "reject"
    assert decisions["temu-run-001"]["next_action"] == "trend_report_only"
    rejected_sources = {item["source_product_id"] for item in result["queue"]["rejected"]}
    assert {"amazon-run-002", "amazon-run-003", "temu-run-001"} <= rejected_sources


def test_adapter_plan_has_no_sensitive_material_and_uses_supplier_matching():
    adapter = load_adapter()
    plan = adapter.build_adapter_plan()
    serialized = json.dumps(plan, ensure_ascii=False).lower()
    for fragment in adapter.DISALLOWED_FRAGMENTS:
        assert fragment not in serialized
    tool_names = {item["tool_name"] for item in plan["tool_resolution"]}
    assert "ali1688_similar_product" in tool_names
    supplier_stage = next(item for item in plan["payload_plans"] if item["stage"] == "supplier_matching")
    assert supplier_stage["tool_name"] == "ali1688_similar_product"
    assert supplier_stage["planned_payload"]["searchName"]


def test_adapter_plan_preserves_temu_gate_and_amazon_queue_policy():
    adapter = load_adapter()
    plan = adapter.build_adapter_plan()
    assert plan["offline_result"]["queued_source_product_ids"] == ["amazon-run-001"]
    assert "temu-run-001" in plan["offline_result"]["rejected_source_product_ids"]
    assert plan["offline_result"]["decision_summary"]["temu-run-001"]["listing_policy"] == "reference_only"
    assert plan["offline_result"]["decision_summary"]["amazon-run-001"]["decision"] == "pass"
    assert plan["offline_result"]["decision_summary"]["amazon-run-001"]["collection_eligibility"] == "eligible"


def _load_live_result():
    assert LIVE_RESULT_PATH.exists(), "Run sorftime_live_probe_p0.py before offline checks."
    assert LIVE_REPORT_PATH.exists(), "Run sorftime_live_probe_p0.py before offline checks."
    return json.loads(LIVE_RESULT_PATH.read_text(encoding="utf-8"))


def test_live_probe_artifacts_are_valid_and_within_call_limits():
    result = _load_live_result()
    json.loads(LIVE_RESULT_PATH.read_text(encoding="utf-8"))
    assert LIVE_REPORT_PATH.read_text(encoding="utf-8").strip()
    assert result["status"] in {"completed", "blocked"}
    assert result["call_counts"]["amazon_search"] <= 1
    assert result["call_counts"]["supplier_match"] <= 1
    assert result["call_counts"]["temu_probe"] == 0
    assert result["business_actions_executed"] is False
    assert result["dianxiaomi_live_collection_executed"] is False
    assert result["secret_redaction_ok"] is True
    if result["status"] == "completed":
        assert result["amazon_sample_count"] >= 1
        assert result["supplier_candidate_count"] >= 1


def test_live_probe_temu_gate_never_enters_queue():
    result = _load_live_result()
    gate = result["temu_gate_result"]
    assert gate["reference_only"] is True
    assert gate["listing_allowed"] is False
    assert gate["queue_entered"] is False


def test_live_probe_outputs_have_no_sensitive_material():
    for path in [LIVE_RESULT_PATH, LIVE_REPORT_PATH]:
        text = path.read_text(encoding="utf-8")
        for pattern in SENSITIVE_PATTERNS:
            assert not pattern.search(text), f"Sensitive material pattern found in {path}"


def test_live_probe_source_image_is_mapped_when_present():
    result = _load_live_result()
    source = result.get("normalized_amazon_sample") or {}
    image_url = source.get("image_url") or source.get("source_image_url")
    if result["status"] == "completed":
        assert image_url, "Completed live probe should map Amazon main image when Sorftime returns one."
        assert source.get("image_url") == source.get("source_image_url")


def test_visual_product_match_result_json_is_valid():
    visual = load_visual_module()
    result = visual.run_visual_match(timeout=8)
    VISUAL_RESULT_PATH.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    VISUAL_REPORT_PATH.write_text(visual.render_report(result), encoding="utf-8")
    assert VISUAL_RESULT_PATH.exists()
    assert VISUAL_REPORT_PATH.exists()
    assert VISUAL_CONTACT_SHEET_PATH.exists()
    assert VISUAL_CONTACT_SHEET_PATH.stat().st_size > 0
    stored = json.loads(VISUAL_RESULT_PATH.read_text(encoding="utf-8"))
    assert stored["schema_version"] == "koko_running.visual_product_match_p0.v1"
    assert stored["business_actions_executed"] is False
    assert stored["dianxiaomi_live_collection_executed"] is False
    assert isinstance(stored["decisions"], list)
    assert stored["decisions"]


def test_visual_decisions_have_required_gate_fields():
    result = json.loads(VISUAL_RESULT_PATH.read_text(encoding="utf-8"))
    allowed_levels = {
        "exact_visual_match",
        "same_product_type_visual_review",
        "weak_visual_reference",
        "visual_mismatch",
        "insufficient_image_evidence",
    }
    allowed_effects = {"pass_allowed", "review_required", "reject_required"}
    for decision in result["decisions"]:
        assert decision["source_product_id"]
        assert decision["supplier_candidate_id"]
        assert "source_image_url" in decision
        assert "supplier_image_url" in decision
        assert decision["visual_match_level"] in allowed_levels
        assert decision["decision_effect"] in allowed_effects
        if decision["visual_match_level"] == "insufficient_image_evidence":
            assert decision["visual_score"] is None
            assert decision["visual_distance"] is None
        else:
            assert isinstance(decision["visual_score"], float)
            assert isinstance(decision["visual_distance"], int)
        assert decision["dianxiaomi_live_collection_allowed"] is False
        if decision["decision_effect"] == "review_required":
            assert decision["queue_dry_run_eligible"] is False
        assert decision["reasons"]


def test_visual_semantic_review_layer_prevents_phone_pouch_false_rejects():
    result = json.loads(VISUAL_RESULT_PATH.read_text(encoding="utf-8"))
    assert result["status"] == "completed"
    assert result["blocked"] == ""
    assert result["source_image_available"] is True
    assert result["supplier_images_loaded"] == 3
    review_levels = {"same_product_type_visual_review", "weak_visual_reference"}
    semantic_reviews = [item for item in result["decisions"] if item["visual_match_level"] in review_levels]
    assert semantic_reviews, "Phone waterproof pouch candidates should enter semantic review, not all reject."
    for decision in semantic_reviews:
        assert decision["decision_effect"] == "review_required"
        assert decision["queue_dry_run_eligible"] is False
        assert decision["dianxiaomi_live_collection_allowed"] is False
        assert decision["semantic_product_type"] == "waterproof_phone_pouch"
        assert decision["semantic_overlap_terms"]


def test_visual_uses_live_source_image_when_available():
    live = _load_live_result()
    source = live.get("normalized_amazon_sample") or {}
    if source.get("image_url") or source.get("source_image_url"):
        result = json.loads(VISUAL_RESULT_PATH.read_text(encoding="utf-8"))
        assert result["blocked"] != "missing_source_image"
        assert result["source_image_url"]


def test_visual_missing_source_or_supplier_image_never_passes():
    result = json.loads(VISUAL_RESULT_PATH.read_text(encoding="utf-8"))
    for decision in result["decisions"]:
        if not decision["source_image_url"] or not decision["supplier_image_url"]:
            assert decision["visual_match_level"] == "insufficient_image_evidence"
            assert decision["decision_effect"] == "review_required"
            assert decision["queue_dry_run_eligible"] is False
    if result["blocked"] == "missing_source_image":
        assert all(decision["decision_effect"] == "review_required" for decision in result["decisions"])


def test_visual_temu_gate_cannot_be_bypassed():
    visual = load_visual_module()
    level, effect = visual.classify_visual_match(0.99, 2)
    assert level == "exact_visual_match"
    probe = json.loads(LIVE_RESULT_PATH.read_text(encoding="utf-8"))
    probe["normalized_amazon_sample"] = {
        "source_platform": "temu",
        "source_product_id": "temu-visual-fixture",
        "image_url": "https://example.invalid/source.jpg",
    }
    probe["normalized_supplier_candidates"] = [
        {
            "supplier_candidate_id": "1688-temu-visual-fixture",
            "first_fields_summary": {"Photo": "https://example.invalid/supplier.jpg"},
        }
    ]
    temp_path = IMPL_DIR / "visual_temu_gate_fixture.json"
    temp_sheet_path = IMPL_DIR / "visual_temu_gate_contact.jpg"
    temp_path.write_text(json.dumps(probe, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        result = visual.run_visual_match(input_path=temp_path, timeout=1, contact_sheet_path=temp_sheet_path)
    finally:
        temp_path.unlink(missing_ok=True)
        temp_sheet_path.unlink(missing_ok=True)
    assert result["source_platform"] == "temu"
    assert result["temu_gate_preserved"] is True
    assert all(decision["queue_dry_run_eligible"] is False for decision in result["decisions"])


def test_visual_outputs_have_no_sensitive_material():
    for path in [VISUAL_RESULT_PATH, VISUAL_REPORT_PATH]:
        text = path.read_text(encoding="utf-8")
        for pattern in SENSITIVE_PATTERNS:
            assert not pattern.search(text), f"Sensitive material pattern found in {path}"
