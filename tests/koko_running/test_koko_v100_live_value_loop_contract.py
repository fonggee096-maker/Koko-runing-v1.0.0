from __future__ import annotations

import json
import importlib.util
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PACKAGE_DIR = ROOT / "docs" / "koko-running" / "v1.0.0-product-package"
RESULT_PATH = PACKAGE_DIR / "out" / "koko_v100_live_value_loop_result.json"
REPORT_PATH = PACKAGE_DIR / "out" / "koko_v100_live_value_loop_report.md"
LIVE_PACKAGE_DIR = PACKAGE_DIR / "user-live-delivery-package"
KOKO_SCRIPTS_DIR = PACKAGE_DIR / "scripts"
KOKO_SCENE6_WRAPPER = KOKO_SCRIPTS_DIR / "koko_scene6_dianxiaomi_live.py"
KOKO_DIANXIAOMI_COLLECT = KOKO_SCRIPTS_DIR / "dianxiaomi_collect.py"
SCENE6_PRECONFIRM_RESULT_PATH = PACKAGE_DIR / "out" / "koko_scene6_preconfirm_result.json"
SCENE6_COLLECTION_QUEUE_PATH = PACKAGE_DIR / "out" / "koko_scene6_collection_queue.json"
HANDOFF_PAYLOAD_PATH = PACKAGE_DIR / "out" / "dianxiaomi_handoff_payload.json"
WEBUI_DIR = PACKAGE_DIR / "webui"
WEBUI_SERVER_PATH = KOKO_SCRIPTS_DIR / "koko_review_webui_server.py"
WEBUI_APPROVAL_STATE_PATH = PACKAGE_DIR / "out" / "koko_review_approval_state.json"
WEBUI_SELECTED_QUEUE_PATH = PACKAGE_DIR / "out" / "koko_review_selected_collection_queue.json"


def load_webui_server():
    spec = importlib.util.spec_from_file_location("koko_review_webui_server", WEBUI_SERVER_PATH)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_result() -> dict:
    assert RESULT_PATH.exists(), "Run koko_v100_live_value_loop.py before contract validation."
    return json.loads(RESULT_PATH.read_text(encoding="utf-8"))


def test_live_value_loop_result_has_required_contract_fields():
    result = load_result()
    required = {
        "schema_version",
        "run_id",
        "generated_at",
        "mode",
        "dry_run",
        "live_network_called",
        "live_business_actions_executed",
        "live_collection_attempted",
        "live_collection_result",
        "source_task",
        "sorftime_amazon_call",
        "temu_call",
        "supplier_recall_call",
        "amazon_sample_count",
        "amazon_attempts",
        "sample_limit",
        "per_sample_evidence",
        "decisions",
        "exact_same_product_gate_evidence",
        "pricing_evidence",
        "risk_gate_evidence",
        "dianxiaomi_handoff",
        "user_action_required",
        "blockers",
        "secret_values_printed",
        "artifacts_written",
    }
    assert required <= set(result)
    assert result["schema_version"] == "koko_running.v1_0_0.live_value_loop_result.v1"
    assert result["mode"] == "live"
    assert result["dry_run"] is False
    assert result["secret_values_printed"] is False
    assert result["live_collection_result"] in {"queued", "draft_created", "blocked", "waiting_user_confirmation", "blocked_user_confirmation_required"}
    assert isinstance(result["amazon_attempts"], list)
    assert isinstance(result["per_sample_evidence"], list)
    assert result["sample_limit"] >= 5
    assert result["amazon_sample_count"] >= 0


def test_temu_reference_only_never_enters_collection():
    result = load_result()
    temu_call = result["temu_call"]
    assert temu_call["listing_policy"] == "reference_only"
    assert temu_call["gate_evidence"]["reference_only"] is True
    assert temu_call["gate_evidence"]["collection_queue_allowed"] is False
    assert temu_call["gate_evidence"]["collection_eligible"] is False
    for decision in result["decisions"]:
        if decision["source_platform"] == "temu":
            assert decision["listing_policy"] == "reference_only"
            assert decision["listing_allowed"] is False
            assert decision["queue_eligible"] is False


def test_successful_live_collection_requires_handle_or_redacted_evidence():
    result = load_result()
    if result["status"] == "pass":
        assert result["live_collection_result"] in {"queued", "draft_created"}
        handoff = result["dianxiaomi_handoff"]
        assert handoff["attempted"] is True
        assert handoff["status"] in {"queued", "draft_created"}
        assert handoff["result_id_or_blocker"]
        assert handoff["result_id_or_blocker"] != "blocked_dianxiaomi_entrypoint_missing"
        assert handoff["redacted_evidence"]
        assert result["live_business_actions_executed"] is True
    else:
        assert result["blockers"]
        assert result["user_action_required"]
        assert result["dianxiaomi_handoff"]["result_id_or_blocker"]


def test_blocked_result_has_blocker_and_user_action_required():
    result = load_result()
    if result["live_collection_result"] == "blocked" or result["status"] != "pass":
        assert result["blockers"]
        assert result["user_action_required"]
        assert result["dianxiaomi_handoff"]["result_id_or_blocker"]


def test_koko_package_contains_owned_scene6_scripts():
    assert KOKO_SCENE6_WRAPPER.exists()
    assert KOKO_DIANXIAOMI_COLLECT.exists()


def test_scene6_entrypoint_and_preconfirm_contract_when_wrapper_exists():
    result = load_result()
    handoff = result["dianxiaomi_handoff"]
    if KOKO_SCENE6_WRAPPER.exists():
        assert handoff["redacted_evidence"]["entrypoint_found"] is True
        assert handoff["redacted_evidence"]["entrypoint_path"] == str(KOKO_SCENE6_WRAPPER)
        assert str(KOKO_SCRIPTS_DIR) in handoff["redacted_evidence"]["entrypoint_path"]
        assert handoff["result_id_or_blocker"] != "blocked_dianxiaomi_entrypoint_missing"

    queue_path = handoff.get("collection_queue_path")
    if not queue_path:
        return
    queue = json.loads((PACKAGE_DIR / queue_path).read_text(encoding="utf-8"))
    selected_rows = queue["selected_rows"]
    assert all(row.get("source_platform") != "temu" for row in selected_rows)
    assert all(row.get("requires_user_confirmation") is True for row in selected_rows)
    assert all(row.get("publish_allowed") is False for row in selected_rows)
    assert all(row.get("product_url") for row in selected_rows)
    assert any(row.get("reference_only") is True for row in queue["discarded_rows"])

    preconfirm_path = handoff.get("preconfirm_result_path")
    assert preconfirm_path
    preconfirm = json.loads((PACKAGE_DIR / preconfirm_path).read_text(encoding="utf-8"))
    assert preconfirm["status"] == "blocked"
    assert preconfirm.get("blocked_reason") == "UserConfirmationRequired"
    assert preconfirm.get("collection_attempted") is False
    assert preconfirm.get("publish_attempted") is False
    assert result["live_collection_attempted"] is False
    assert handoff["live_collection_attempted"] is False
    assert handoff["publish_attempted"] is False


def test_required_scene6_artifacts_and_queue_contract():
    assert SCENE6_PRECONFIRM_RESULT_PATH.exists()
    assert SCENE6_COLLECTION_QUEUE_PATH.exists()
    assert HANDOFF_PAYLOAD_PATH.exists()

    preconfirm = json.loads(SCENE6_PRECONFIRM_RESULT_PATH.read_text(encoding="utf-8"))
    assert preconfirm["blocked_reason"] == "UserConfirmationRequired"
    assert preconfirm["collection_attempted"] is False
    assert preconfirm["publish_attempted"] is False

    queue = json.loads(SCENE6_COLLECTION_QUEUE_PATH.read_text(encoding="utf-8"))
    for row in queue["selected_rows"]:
        assert row.get("source_platform") == "amazon"
        assert "1688.com" in row.get("product_url", "")
        assert row.get("requires_user_confirmation") is True
        assert row.get("publish_allowed") is False
    assert all(row.get("source_platform") != "temu" for row in queue["selected_rows"])

    handoff_payload = json.loads(HANDOFF_PAYLOAD_PATH.read_text(encoding="utf-8"))
    assert handoff_payload["status"] == "waiting_user_confirmation"
    assert handoff_payload["live_collection_attempted"] is False


def test_result_report_and_live_package_do_not_depend_on_coco_profile():
    paths = [RESULT_PATH]
    if REPORT_PATH.exists():
        paths.append(REPORT_PATH)
    if SCENE6_PRECONFIRM_RESULT_PATH.exists():
        paths.append(SCENE6_PRECONFIRM_RESULT_PATH)
    if HANDOFF_PAYLOAD_PATH.exists():
        paths.append(HANDOFF_PAYLOAD_PATH)
    if LIVE_PACKAGE_DIR.exists():
        paths.extend(path for path in LIVE_PACKAGE_DIR.iterdir() if path.is_file())

    forbidden = ("/home/frankie/.hermes/profiles/coco-v1_1_2", "profiles/coco-v1_1_2", "Coco Scene6")
    for path in paths:
        text = path.read_text(encoding="utf-8")
        for marker in forbidden:
            assert marker not in text, f"{marker} found in {path}"


def test_live_evidence_never_uses_offline_placeholders():
    result = load_result()
    text = json.dumps(result, ensure_ascii=False)
    assert "offline_fixture_placeholder" not in text
    assert "fixture://local-placeholder" not in text
    for decision in result["decisions"]:
        visual = decision.get("visual_evidence") or {}
        assert visual.get("evidence_mode") in {
            "live_image_downloaded",
            "live_image_url_only",
            "blocked_image_download",
        }
        assert visual.get("no_live_image_fetch") is False


def test_live_package_exists_when_live_amazon_1688_decision_reached():
    result = load_result()
    reached = (
        result["sorftime_amazon_call"]["status"] == "passed"
        and result["supplier_recall_call"]["status"] == "passed"
        and bool(result["decisions"])
    )
    if not reached:
        return
    for filename in [
        "README.md",
        "live_delivery_index.json",
        "live_delivery_report.md",
        "live_delivery_summary.md",
        "live_acceptance_checklist.md",
    ]:
        assert (LIVE_PACKAGE_DIR / filename).exists()
    index = json.loads((LIVE_PACKAGE_DIR / "live_delivery_index.json").read_text(encoding="utf-8"))
    assert index["mode"] == "live"
    assert index["dry_run"] is False
    assert index["secret_values_printed"] is False
    assert index["active_acceptance_scenarios"]
    assert index["active_acceptance_scenarios"][0]["scenario_id"] == "user_test_20260613_high_threshold_selection"


def test_report_and_result_do_not_contain_obvious_secret_values():
    paths = [RESULT_PATH]
    if REPORT_PATH.exists():
        paths.append(REPORT_PATH)
    for path in paths:
        text = path.read_text(encoding="utf-8")
        lowered = text.lower()
        assert "bearer " not in lowered
        assert "authorization:" not in lowered
        assert "cookie:" not in lowered
        assert "sk-" not in text


def test_review_webui_files_exist_and_delivery_index_exposes_entrypoint():
    for path in [
        WEBUI_DIR / "review_workbench.html",
        WEBUI_DIR / "review_workbench.css",
        WEBUI_DIR / "review_workbench.js",
        WEBUI_DIR / "README.md",
        WEBUI_SERVER_PATH,
        WEBUI_APPROVAL_STATE_PATH,
        WEBUI_SELECTED_QUEUE_PATH,
    ]:
        assert path.exists(), f"missing {path}"
    index = json.loads((LIVE_PACKAGE_DIR / "live_delivery_index.json").read_text(encoding="utf-8"))
    assert index["webui_entrypoint"] == "webui/review_workbench.html"
    assert index["webui_server"] == "scripts/koko_review_webui_server.py"


def test_review_webui_state_contract_and_temu_reference_only_disabled():
    server = load_webui_server()
    state = server.build_state()
    assert state["schema_version"] == "koko_running.v1_0_0.review_workbench_state.v1"
    assert state["safe_boundary"]["no_publish"] is True
    assert state["safe_boundary"]["publish_attempted"] is False
    assert state["summary"]["amazon_sample_count"] >= 0
    assert state["summary"]["temu_reference_only_count"] >= 1
    assert state["summary"]["review_candidate_count"] >= 1
    temu_rows = [row for row in state["rows"] if row["source_platform"] == "temu"]
    assert temu_rows
    assert all(row["listing_policy"] == "reference_only" for row in temu_rows)
    assert all(row["eligible"] is False for row in temu_rows)
    assert all("参考" in row["disabled_reason"] or "reference_only" in row["disabled_reason"] for row in temu_rows)


def test_review_webui_user_text_mapping_contains_required_chinese_labels():
    server = load_webui_server()
    required = {
        "review_to_user_confirm": "建议人工确认",
        "pass": "建议采集",
        "reject": "不建议采集",
        "blocked": "暂不可采",
        "reference_only": "仅供参考",
        "listing_candidate": "可进入采集候选",
        "eligible": "可采集",
        "not_eligible": "不可采集",
        "UserConfirmationRequired": "等待用户确认",
        "preconfirm_only": "仅生成审核队列，未执行真实采集",
        "live_user_confirmed": "已由用户确认采集",
        "negative_potential_index": "潜力指标偏弱",
        "missing_aplus": "页面内容证据不足",
        "category_fit_unclear": "类目匹配不明确",
        "high": "高风险",
        "none": "未发现明显风险",
    }
    assert required.items() <= server.USER_TEXT.items()
    state = server.build_state()
    assert state["user_text"]["review_to_user_confirm"] == "建议人工确认"
    assert any(row["labels"]["decision"] != row["decision"] for row in state["rows"])


def test_review_webui_state_includes_seven_chinese_workflow_steps():
    server = load_webui_server()
    state = server.build_state()
    labels = [step["label"] for step in state["workflow_steps"]]
    assert labels == [
        "运营任务解析",
        "Amazon 机会发现",
        "Temu 趋势参考",
        "1688 货源匹配",
        "Koko 决策评分",
        "用户审核确认",
        "店小秘草稿采集",
    ]
    assert len(state["workflow_steps"]) == 7
    assert {step["status"] for step in state["workflow_steps"]} <= {"已完成", "当前步骤", "未开始", "已阻断"}


def test_review_save_approval_supports_row_reviews_and_cleans_invalid_selected_ids():
    server = load_webui_server()
    state = server.build_state()
    eligible = next(row for row in state["rows"] if row["eligible"])
    temu = next(row for row in state["rows"] if row["source_platform"] == "temu")
    rejected = next(row for row in state["rows"] if not row["eligible"] and row["source_platform"] == "amazon")
    approval = server.save_approval(
        [eligible["id"], temu["id"], rejected["id"], "missing-id"],
        row_reviews={
            eligible["id"]: {"action": "approve", "reason": "manual_note", "note": "确认采集"},
            temu["id"]: {"action": "approve", "reason": "manual_note", "note": "Temu 只能参考"},
            rejected["id"]: {"action": "reject", "reason": "potential_weak", "note": "潜力偏弱"},
        },
    )
    assert approval["selected_ids"] == [eligible["id"]]
    assert temu["id"] in approval["ignored_ids"]
    assert rejected["id"] in approval["ignored_ids"]
    assert "missing-id" in approval["ignored_ids"]
    assert approval["row_reviews"][eligible["id"]]["action"] == "approve"
    assert approval["row_reviews"][temu["id"]]["action"] == "review"
    assert approval["row_reviews"][rejected["id"]]["action"] == "reject"
    assert approval["publish_attempted"] is False


def test_review_selected_queue_contains_only_checked_amazon_eligible_rows():
    server = load_webui_server()
    state = server.build_state()
    eligible_rows = [row for row in state["rows"] if row["eligible"]]
    assert len(eligible_rows) >= 2
    requested_ids = [eligible_rows[0]["id"], eligible_rows[1]["id"]]
    requested_ids.extend(row["id"] for row in state["rows"] if row["source_platform"] == "temu")
    queue = server.build_selected_queue(requested_ids)
    assert queue["selected_count"] == 2
    assert queue["publish_allowed"] is False
    assert queue["publish_attempted"] is False
    assert queue["live_collection_attempted"] is False
    assert {row["decision_id"] for row in queue["selected_rows"]} == set(requested_ids[:2])
    assert all(row["source_platform"] == "amazon" for row in queue["selected_rows"])
    assert all(row.get("product_url") for row in queue["selected_rows"])
    assert all(row.get("requires_user_confirmation") is True for row in queue["selected_rows"])
    assert all(row.get("publish_allowed") is False for row in queue["selected_rows"])
    approval = json.loads(WEBUI_APPROVAL_STATE_PATH.read_text(encoding="utf-8"))
    assert set(approval["selected_ids"]) == set(requested_ids[:2])
    assert any(row_id not in approval["selected_ids"] for row_id in requested_ids[2:])


def test_review_collect_uses_only_approved_eligible_amazon_rows_and_ignores_temu_approval():
    server = load_webui_server()
    state = server.build_state()
    eligible_rows = [row for row in state["rows"] if row["eligible"]]
    temu = next(row for row in state["rows"] if row["source_platform"] == "temu")
    pending = eligible_rows[1]
    queue = server.build_selected_queue(
        [],
        row_reviews={
            eligible_rows[0]["id"]: {"action": "approve", "reason": "", "note": ""},
            pending["id"]: {"action": "review", "reason": "manual_note", "note": "稍后看"},
            temu["id"]: {"action": "approve", "reason": "", "note": "不应进入队列"},
        },
    )
    assert queue["selected_count"] == 1
    assert {row["decision_id"] for row in queue["selected_rows"]} == {eligible_rows[0]["id"]}
    assert all(row["source_platform"] == "amazon" for row in queue["selected_rows"])
    approval = json.loads(WEBUI_APPROVAL_STATE_PATH.read_text(encoding="utf-8"))
    assert temu["id"] in approval["ignored_ids"]
    assert pending["id"] not in approval["selected_ids"]
    assert queue["publish_attempted"] is False


def test_review_webui_dry_collect_fixture_keeps_publish_false_and_no_live_attempt():
    server = load_webui_server()
    state = server.build_state()
    selected_ids = [row["id"] for row in state["rows"] if row["eligible"]][:1]
    result = server.run_collect(selected_ids, live=False)
    assert result["webui_collect_mode"] == "preconfirm_only"
    assert result["review_selected_count"] == 1
    assert result["collection_attempted"] is False
    assert result["publish_attempted"] is False
    assert result["blocked_reason"] == "UserConfirmationRequired"
    assert result["webui_collect_mode_label"] == "仅生成审核队列，未执行真实采集"


def test_review_webui_p11_exposes_amazon_and_temu_result_links():
    server = load_webui_server()
    state = server.build_state()
    assert state["detail_links"]["amazon_results"] == "/detail/source/amazon"
    assert state["detail_links"]["temu_results"] == "/detail/source/temu"
    assert state["source_lists"]["amazon"]
    assert state["source_lists"]["temu"]

    amazon_title, amazon_html = server.render_source_results("amazon")
    temu_title, temu_html = server.render_source_results("temu")
    assert amazon_title == "Amazon 选品结果"
    assert "打开原产品网址" in amazon_html
    assert "USD $" in amazon_html
    assert temu_title == "Temu 选品参考趋势结果"
    assert "reference_only" in temu_html
    assert "不进入采集队列" in temu_html


def test_review_webui_p11_rows_include_chinese_and_english_titles():
    server = load_webui_server()
    state = server.build_state()
    for row in state["rows"]:
        assert row["title_zh"]
        assert any("\u4e00" <= char <= "\u9fff" for char in row["title_zh"])
        assert row["title_en"] or row["source_platform"] == "temu"
    assert any(row["title_zh"] != row["title_en"] for row in state["rows"])


def test_review_webui_p11_amazon_rows_have_clickable_original_product_urls():
    server = load_webui_server()
    state = server.build_state()
    amazon_rows = [row for row in state["rows"] if row["source_platform"] == "amazon"]
    assert amazon_rows
    for row in amazon_rows:
        assert row["amazon_source_url"].startswith("https://www.amazon.com/dp/")
        assert row["source_product_id"] in row["amazon_source_url"]


def test_review_webui_p11_image_detail_is_business_html_not_json_or_code():
    server = load_webui_server()
    state = server.build_state()
    row = next(row for row in state["rows"] if row["source_image_full_url"] and row["supplier_image_full_url"])
    title, html, status = server.render_image_detail(row["id"])
    assert status.value == 200
    assert "图片证据对比" in title
    assert "源产品图片" in html
    assert "1688 / SKU 图片" in html
    assert "large-product-image" in html
    assert row["source_product_id"] in html
    assert row["offer_id"] in html
    assert "<pre" not in html
    assert "application/json" not in html


def test_review_webui_p11_price_labels_keep_usd_and_cny_separate():
    server = load_webui_server()
    state = server.build_state()
    amazon_row = next(row for row in state["rows"] if row["source_platform"] == "amazon" and row["amazon_price"])
    assert amazon_row["amazon_price_currency"] == "USD"
    assert amazon_row["supplier_price_currency"] == "CNY"
    assert amazon_row["amazon_price_label"].startswith("USD $")
    assert amazon_row["supplier_price_label"].startswith("CNY ¥")
    assert "CNY" not in amazon_row["amazon_price_label"]
    assert "USD" not in amazon_row["supplier_price_label"]


def test_review_webui_p11_risk_detail_link_shows_koko_conclusion_and_boundaries():
    server = load_webui_server()
    state = server.build_state()
    row = state["rows"][0]
    assert row["risk_detail_url"] == f"/detail/risk/{row['id']}"
    title, html, status = server.render_risk_detail(row["id"])
    assert status.value == 200
    assert title.startswith("Koko 风险分析")
    for field in [
        "为什么标为风险",
        "证据依据",
        "对采集/发布的影响",
        "建议用户动作",
        "采集结论",
        "发布结论",
        "collection_attempted=false",
        "publish_attempted=false",
        "preconfirm_only",
    ]:
        assert field in html
    temu = next(row for row in state["rows"] if row["source_platform"] == "temu")
    assert temu["eligible"] is False
    assert "reference_only" in server.render_risk_detail(temu["id"])[1]


def test_review_webui_p12_risk_explanation_uses_business_language():
    server = load_webui_server()
    state = server.build_state()
    high_risk = next(row for row in state["rows"] if row["risk_level"] == "high")
    explanation = high_risk["risk_business_explanation"]
    assert "为什么" in explanation["why_high_risk"] or "因为" in explanation["why_high_risk"]
    assert "依据" in explanation["evidence_basis"]
    assert "影响" in explanation["impact"]
    assert "建议动作" in explanation["recommended_action"]

    _, html, status = server.render_risk_detail(high_risk["id"])
    assert status.value == 200
    assert "标为高风险" in html
    assert "证据依据" in html
    assert "不会自动进入发布流程" in html or "不会发布" in html
    assert "核对英文标题" in html
    assert "risk_flags" not in html


def test_review_webui_p12_temu_local_link_and_external_warning_are_available():
    server = load_webui_server()
    state = server.build_state()
    assert state["detail_links"]["temu_results"] == "/detail/source/temu"
    title, html = server.render_source_results("temu")
    assert title == "Temu 选品参考趋势结果"
    assert "外部原链接可能不可访问/仅作来源记录" in html
    assert "外部平台链接可能因登录/地区/风控不可访问" in html
    assert "Koko 本地已保留趋势参考结果" in html
    assert "Temu reference_only 不采集" in html

    source_title, source_html = server.render_source_results("amazon")
    assert source_title == "Amazon 选品结果"
    assert source_html
    for row in state["rows"]:
        image_title, image_html, image_status = server.render_image_detail(row["id"])
        risk_title, risk_html, risk_status = server.render_risk_detail(row["id"])
        assert image_status.value == 200, image_title
        assert image_html
        assert risk_status.value == 200, risk_title
        assert risk_html


def test_review_webui_p12_1688_candidates_are_grouped_and_explained():
    server = load_webui_server()
    state = server.build_state()
    grouped = [row for row in state["rows"] if row["source_platform"] == "amazon" and row["candidate_group_size"] > 1]
    assert grouped
    for row in grouped:
        assert row["candidate_rank"] >= 1
        assert row["candidate_rank"] <= row["candidate_group_size"]
        assert "一品多候选说明" in row["candidate_group_note"]
        assert "不是重复采集" in row["candidate_group_note"]
        assert "最终只采用户确认通过的候选" in row["candidate_group_note"]
        assert "匹配依据" in row["match_basis"]
        assert row["candidate_decision_explanation"]

    js = (WEBUI_DIR / "review_workbench.js").read_text(encoding="utf-8")
    assert "候选排名" in js
    assert "candidate_group_note" in js
    assert "match_basis" in js
    assert "candidate_decision_explanation" in js


def test_review_webui_p12_layout_keeps_review_actions_visible_without_horizontal_scroll():
    css = (WEBUI_DIR / "review_workbench.css").read_text(encoding="utf-8")
    html = (WEBUI_DIR / "review_workbench.html").read_text(encoding="utf-8")
    js = (WEBUI_DIR / "review_workbench.js").read_text(encoding="utf-8")
    assert ".shell-band" in css
    assert "max-width: 1224px" in css
    assert "overflow-x: visible" in css
    assert "min-width: 0" in css
    assert "min-width: 1180px" not in css
    assert "table-layout: fixed" in css
    assert ".review-sticky" not in css
    assert re.search(r"(^|[;{])\s*right\s*:\s*0\s*;", css) is None
    assert "compact-review-layout" in html
    assert "Koko 判断 / 风险 / 采集资格" in html
    assert "1688 货源 / 图片证据" in html
    assert 'class="review-cell review-action-cell"' in js
    assert "candidateCell(row)" in js
    assert "judgementCell(row, decisionLabel, policyLabel, eligibilityLabel)" in js
    assert "查看候选说明 / 匹配依据" in js
    assert 'class="panel shell-band"' in html
    assert 'class="summary-grid shell-band"' in html


def test_review_webui_files_do_not_depend_on_coco_profile_or_contain_secrets():
    paths = [
        WEBUI_SERVER_PATH,
        WEBUI_DIR / "review_workbench.html",
        WEBUI_DIR / "review_workbench.css",
        WEBUI_DIR / "review_workbench.js",
        WEBUI_DIR / "README.md",
        WEBUI_APPROVAL_STATE_PATH,
        WEBUI_SELECTED_QUEUE_PATH,
    ]
    forbidden = (
        "/home/frankie/.hermes/profiles/coco-v1_1_2",
        "profiles/coco-v1_1_2",
        "Coco Scene6",
        "bearer ",
        "authorization:",
        "cookie:",
        "sk-",
    )
    for path in paths:
        text = path.read_text(encoding="utf-8").lower()
        for marker in forbidden:
            assert marker.lower() not in text, f"{marker} found in {path}"
