"""Koko report and delivery package presenter service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def numeric(value: Any, default: float = 0.0) -> float:
    try:
        return float(str(value).replace("$", "").replace("¥", "").strip())
    except (TypeError, ValueError):
        return default


def source_by_id(result: dict[str, Any], source_id: Any) -> dict[str, Any]:
    for source in result.get("sources") or []:
        if str(source.get("source_product_id") or "") == str(source_id or ""):
            return source
    return {}


def supplier_by_id(result: dict[str, Any], supplier_id: Any) -> dict[str, Any]:
    for supplier in result.get("supplier_candidates") or []:
        if str(supplier.get("supplier_candidate_id") or supplier.get("offer_id") or "") == str(supplier_id or ""):
            return supplier
    return {}


def render_report(result: dict[str, Any]) -> str:
    collection = result["live_collection_result"]
    if result["status"] == "pass":
        conclusion = "live 链路已跑通到真实数据决策，且没有记录到阻塞项。"
    elif result["status"] == "partial":
        conclusion = "live 数据获取与决策已有 evidence；Koko Scene6 店小秘采集入口已内化到 Koko package，但真实采集等待用户确认。"
    else:
        conclusion = "live 交付候选被阻塞，未达到真实 Amazon + 1688 + 决策闭环。"
    lines = [
        "# Koko Running v1.0.0 Live Value-Loop Report",
        "",
        "## 业务结论",
        "",
        f"- 当前状态：`{result['status']}`。",
        f"- 结论：{conclusion}",
        f"- Sorftime Amazon live：`{result['sorftime_amazon_call']['status']}`。",
        f"- Amazon samples：`{result['amazon_sample_count']}` / sample_limit `{result['sample_limit']}`。",
        f"- Temu live reference：`{result['temu_call']['status']}`，门禁为 `reference_only`，不进入采集。",
        f"- 1688 live recall：`{result['supplier_recall_call']['status']}`，候选数 `{result['supplier_recall_call']['candidate_count']}`。",
        f"- 店小秘 live collection：`{collection}`；business action executed=`{result['live_business_actions_executed']}`。",
        f"- Active acceptance scenarios：`{', '.join(item['scenario_id'] for item in result['active_acceptance_scenarios'])}`。",
        "",
        "## Active Acceptance Scenarios",
        "",
    ]
    diversity = (result.get("task_level_acceptance") or {}).get("diverse_category_requirement")
    if diversity:
        lines[12:12] = [
            f"- 任务级类目多样性：`{diversity['status']}`；类目 `{diversity['actual_distinct_categories']}/{diversity['required_distinct_categories']}`，商品 `{diversity['actual_product_count']}/{diversity['required_product_count']}`。",
            f"- 类目多样性原因：{diversity['reason']}",
        ]
    for scenario in result["active_acceptance_scenarios"]:
        lines.append(
            "- `{}`: `{}` criteria `{}`".format(
                scenario["scenario_id"],
                scenario.get("scenario_name") or "",
                scenario["criterion_count"],
            )
        )
    lines.extend(["", "## Decisions", ""])
    if not result["decisions"]:
        lines.append("- No decision output.")
    for item in result["decisions"]:
        reasons = "; ".join(item.get("reasons") or ["none"])
        gate = item.get("exact_same_product_gate", {})
        lines.append(
            f"- `{item['source_product_id']}` / `{item['source_platform']}`: decision `{item['decision']}`, "
            f"judgment `{item['operational_judgment']}`, score `{item['score']}`, exact gate `{gate.get('gate_status')}`. Reasons: {reasons}"
        )
        for scenario_id, gate_result in (item.get("acceptance_gates") or {}).items():
            summary = gate_result.get("summary") or {}
            lines.append(
                "- Acceptance gate `{}`: `{}` (pass `{}`, review `{}`, reject `{}`, blocked `{}`)".format(
                    scenario_id,
                    gate_result.get("status"),
                    summary.get("pass_count", 0),
                    summary.get("review_count", 0),
                    summary.get("reject_count", 0),
                    summary.get("blocked_count", 0),
                )
            )
            for criterion_id, criterion_result in (gate_result.get("criteria") or {}).items():
                if criterion_result.get("status") == "pass":
                    continue
                lines.append(
                    "- Acceptance criterion `{}`: `{}` - {}".format(
                        criterion_id,
                        criterion_result.get("status"),
                        criterion_result.get("reason", "no reason"),
                    )
                )
    lines.extend(["", "## Live Evidence", ""])
    for key in ("sorftime_amazon_call", "temu_call", "supplier_recall_call"):
        call = result[key]
        lines.append(
            f"- `{key}` attempted=`{call['attempted']}` status=`{call['status']}` tool=`{call['tool']}` "
            f"calls=`{call['call_count']}` samples=`{call['sample_count']}` blocker=`{call.get('blocker') or 'none'}`"
        )
    lines.extend(["", "## Per Sample Evidence", ""])
    for item in result.get("per_sample_evidence", []):
        lines.append(
            f"- `{item.get('source_product_id')}` suppliers=`{item.get('supplier_candidate_count')}` "
            f"decision=`{item.get('decision')}` blocker=`{item.get('blocker') or 'none'}`"
        )
    lines.extend(
        [
            "",
            "## Boundaries",
            "",
            "- `mode=live`, `dry_run=false`。",
            "- Temu 永远 `reference_only`，没有进入店小秘采集队列。",
            "- `review_to_user_confirm` 只进入人工复核清单，不等于 pass，不进入店小秘采集队列。",
            "- Koko Scene6 店小秘采集入口仅执行未确认态验证；没有传 `--user-confirmed`。",
            "- 未发布真实商品。",
            "- 未打印或写入任何密钥值；产物只保留 key 名称和 redacted shape。",
            "",
            "## Blockers / User Action",
            "",
        ]
    )
    if result["blockers"]:
        lines.extend(f"- {item}" for item in result["blockers"])
    else:
        lines.append("- none")
    if result["user_action_required"]:
        lines.extend(["", "需要老方处理：", *[f"- {item}" for item in result["user_action_required"]]])
    return "\n".join(lines) + "\n"


def decision_bucket(decision: dict[str, Any]) -> str:
    if decision.get("source_platform") == "temu":
        return "reference_only"
    if decision.get("decision") == "pass":
        return "recommended_collection"
    if decision.get("decision") in {"review_to_user_confirm", "review", "blocked"}:
        return "manual_review"
    return "rejected"


def compact_money(value: Any, currency: str = "") -> str:
    if value in (None, "", [], {}):
        return "未知"
    amount = numeric(value, default=0)
    text = f"{amount:.2f}".rstrip("0").rstrip(".")
    if currency and amount < 0:
        return f"-{currency}{abs(amount):.2f}".rstrip("0").rstrip(".")
    return f"{currency}{text}" if currency else text


ZH_STATUS = {
    "blocked": "已阻断",
    "eligible": "可采集",
    "manual_review_required": "需要人工复核",
    "partial": "部分完成",
    "pass": "通过",
    "pending": "待复核",
    "reference_only": "仅供参考",
    "reject": "不通过",
    "review": "人工复核",
    "review_to_user_confirm": "等待用户确认",
    "unknown": "未知",
    "waiting_user_confirmation": "等待用户确认",
}

ZH_REASON = {
    "High-risk exclusion keyword matched": "命中高风险排除词",
    "High-risk exclusion keyword matched; product cannot auto-pass.": "命中高风险排除词，Koko 不能自动判定为通过。",
    "product cannot auto-pass.": "Koko 不能自动判定为通过",
    "exact gate did not pass": "1688 同款门禁未通过",
    "live_sample_limit_reached_no_pass": "本次 live 样本达到上限，但没有出现可自动采集的 pass 商品",
    "manual_review_required_no_pass_for_dianxiaomi_collection": "无通过商品，店小秘采集前需要人工复核",
}


def zh_value(value: Any) -> str:
    if value in (None, "", [], {}):
        return "未知"
    return ZH_STATUS.get(str(value), str(value))


def zh_reason(value: Any) -> str:
    if value in (None, "", [], {}):
        return "无补充原因"
    text = str(value).strip()
    if not text:
        return "无补充原因"
    parts = [part.strip() for part in text.split(";") if part.strip()]
    translated = [ZH_REASON.get(part, part) for part in parts]
    return "；".join(translated)


def render_operational_decision_report(result: dict[str, Any]) -> str:
    buckets = {
        "recommended_collection": [],
        "manual_review": [],
        "rejected": [],
        "reference_only": [],
    }
    for decision in result.get("decisions") or []:
        buckets[decision_bucket(decision)].append(decision)
    source_task = result.get("source_task") or {}
    selected_model = source_task.get("selected_parameter_model") or {}
    lines = [
        "# Koko Running 运营决策报告",
        "",
        "## 结论摘要",
        "",
        f"- 当前状态：{zh_value(result.get('status'))}（内部状态：`{result.get('status')}`）。",
        f"- 推荐采集：`{len(buckets['recommended_collection'])}`。",
        f"- 人工复核：`{len(buckets['manual_review'])}`。",
        f"- 放弃：`{len(buckets['rejected'])}`。",
        f"- 仅供参考：`{len(buckets['reference_only'])}`。",
        f"- 店小秘状态：{zh_value((result.get('dianxiaomi_handoff') or {}).get('status'))}；未自动发布。",
        "",
        "## 任务与模型",
        "",
        f"- 任务类目：{source_task.get('category') or '未知'}",
        f"- 参数模型：`{selected_model.get('model_id') or source_task.get('model_id') or 'unknown'}` / {selected_model.get('model_name') or source_task.get('model') or '未知'}",
        f"- 模型迁移状态：{zh_value(selected_model.get('migration_status'))}。",
        f"- Sorftime 未确认支持字段数：`{selected_model.get('unsupported_filter_count', 0)}`。",
        "",
        "## 推荐采集",
        "",
    ]
    if not buckets["recommended_collection"]:
        lines.append("- 暂无。")
    for decision in buckets["recommended_collection"]:
        lines.extend(render_operational_decision_item(result, decision))
    lines.extend(["", "## 人工复核", ""])
    if not buckets["manual_review"]:
        lines.append("- 暂无。")
    for decision in buckets["manual_review"]:
        lines.extend(render_operational_decision_item(result, decision))
    lines.extend(["", "## 放弃", ""])
    if not buckets["rejected"]:
        lines.append("- 暂无。")
    for decision in buckets["rejected"]:
        lines.extend(render_operational_decision_item(result, decision))
    lines.extend(["", "## Temu 趋势参考", ""])
    if not buckets["reference_only"]:
        lines.append("- 暂无。")
    for decision in buckets["reference_only"]:
        lines.extend(render_operational_decision_item(result, decision))
    worklist = result.get("manual_review_worklist") or {}
    lines.extend(
        [
            "",
            "## 下一步动作",
            "",
            f"- 人工复核任务数：`{worklist.get('task_count', 0)}`。",
            f"- 复核任务类型：`{json.dumps(worklist.get('action_type_counts', {}), ensure_ascii=False, sort_keys=True)}`。",
            "- 只有 `decision=pass` 且 `collection_eligibility=eligible` 的 Amazon 商品可以进入店小秘采集。",
            "- Temu 来源只做趋势参考，禁止直接进入采集。",
        ]
    )
    return "\n".join(lines) + "\n"


def render_operational_decision_item(result: dict[str, Any], decision: dict[str, Any]) -> list[str]:
    source = source_by_id(result, decision.get("source_product_id"))
    supplier = supplier_by_id(result, decision.get("supplier_candidate_id"))
    pricing = decision.get("pricing") or {}
    gate = decision.get("exact_same_product_gate") or {}
    compliance = decision.get("compliance_review") or {}
    summary = decision.get("acceptance_gate_summary") or {}
    title = source.get("title") or decision.get("source_product_id")
    reasons = decision.get("reasons") or []
    top_reasons = list(dict.fromkeys(zh_reason(item) for item in reasons))[:3] if reasons else ["无补充原因"]
    return [
        f"- `{decision.get('source_product_id')}`：{title}",
        f"  - 决策：{zh_value(decision.get('decision'))} / {decision.get('operational_judgment') or '无'}；下一步：`{decision.get('next_action') or 'none'}`。",
        f"  - 利润：净利 `{compact_money(pricing.get('net_profit_usd'), '$')}`，净利率 `{pricing.get('net_margin') if pricing.get('net_margin') not in (None, '') else '未知'}`，Amazon 价 `{compact_money((pricing or {}).get('amazon_price_usd') or source.get('price'), '$')}`，1688 价 `{compact_money((pricing or {}).get('supplier_price_cny') or supplier.get('price'), '¥')}`。",
        f"  - 1688：同款门禁 {zh_value(gate.get('gate_status'))}，供应商 `{supplier.get('supplier_candidate_id') or '无'}`，证据 `{(decision.get('visual_evidence') or {}).get('contact_sheet_path') or '无'}`。",
        f"  - 风险：合规复核 {zh_value(compliance.get('status'))}，验收 {zh_value(summary.get('status'))}。",
        f"  - 原因：{'; '.join(str(item) for item in top_reasons)}",
    ]


def live_index(result: dict[str, Any], *, manual_review_worklist_path: str = "out/manual_review_worklist.json") -> dict[str, Any]:
    recommended = [item for item in result["decisions"] if item.get("decision") == "pass"]
    reference = [item for item in result["decisions"] if item.get("source_platform") == "temu"]
    blocked = result["status"] != "pass"
    return {
        "package_version": "1.0.0",
        "package_type": "user_live_delivery_package",
        "intended_recipient": "shirley_lao_fang_acceptance",
        "mode": "live",
        "dry_run": False,
        "blocked": blocked,
        "status": result["status"],
        "live_network_called": result["live_network_called"],
        "live_business_actions_executed": result["live_business_actions_executed"],
        "live_collection_result": result["live_collection_result"],
        "active_acceptance_scenarios": result.get("active_acceptance_scenarios", []),
        "amazon_sample_count": result.get("amazon_sample_count", 0),
        "sample_limit": result.get("sample_limit"),
        "dianxiaomi_handoff_payload": result["dianxiaomi_handoff"].get("handoff_payload_path"),
        "scene6_collection_queue": result["dianxiaomi_handoff"].get("collection_queue_path"),
        "scene6_preconfirm_result": result["dianxiaomi_handoff"].get("preconfirm_result_path"),
        "scene6_preconfirm_report": result["dianxiaomi_handoff"].get("preconfirm_report_path"),
        "manual_review_worklist": manual_review_worklist_path,
        "manual_review_task_count": (result.get("manual_review_worklist") or {}).get("task_count", 0),
        "source_result_path": "out/koko_v100_live_value_loop_result.json",
        "source_report_path": "out/koko_v100_live_value_loop_report.md",
        "operational_decision_report_path": "out/koko_v100_operational_decision_report.md",
        "task_intent_path": "out/task_intent.json",
        "search_strategy_path": "out/search_strategy.json",
        "recommended_collection": [
            {
                "source_product_id": item["source_product_id"],
                "supplier_candidate_id": item.get("supplier_candidate_id"),
                "queue_eligible": item.get("queue_eligible"),
                "dianxiaomi_handoff": result["dianxiaomi_handoff"]["status"],
            }
            for item in recommended
        ],
        "reference_only": [
            {
                "source_product_id": item["source_product_id"],
                "listing_policy": item["listing_policy"],
                "queue_eligible": item["queue_eligible"],
            }
            for item in reference
        ],
        "blockers": result["blockers"],
        "user_action_required": result["user_action_required"],
        "secret_values_printed": False,
        "acceptance_boundary": {
            "temu_reference_only": True,
            "no_publish": True,
            "no_secret_values": True,
            "shirley_final_judgment_required": True,
        },
    }


def render_live_package_md(result: dict[str, Any], filename: str) -> str:
    if filename == "README.md":
        title = "# Koko Running v1.0.0 Live Delivery Package"
    elif filename == "live_delivery_summary.md":
        title = "# Live Delivery Summary"
    elif filename == "live_acceptance_checklist.md":
        title = "# Live Acceptance Checklist"
    elif filename == "manual_review_worklist.md":
        title = "# Manual Review Worklist"
    else:
        title = "# Live Delivery Report"
    lines = [
        title,
        "",
        f"- Status: `{result['status']}`",
        f"- Mode: `live`",
        f"- Dry run: `false`",
        f"- Live network called: `{result['live_network_called']}`",
        f"- Live collection result: `{result['live_collection_result']}`",
        f"- Sorftime Amazon: `{result['sorftime_amazon_call']['status']}`",
        f"- Temu: `{result['temu_call']['status']}` / `reference_only`",
        f"- 1688 recall: `{result['supplier_recall_call']['status']}`",
        f"- Dianxiaomi handoff: `{result['dianxiaomi_handoff']['status']}`",
        "",
        "## Boundary",
        "",
        "- Temu reference only; no Temu item entered collection.",
        "- Review candidates are waiting for user confirmation; they are not pass.",
        "- Scene6/Dianxiaomi preconfirm ran without --user-confirmed.",
        "- No product was published.",
        "- No secret values are included.",
        "- This package is evidence for Shirley; it does not claim final acceptance.",
        "",
        "## Blockers",
        "",
    ]
    lines.extend(f"- {item}" for item in (result["blockers"] or ["none"]))
    if filename == "manual_review_worklist.md":
        worklist = result.get("manual_review_worklist") or {}
        lines.extend(["", "## Review Tasks", "", f"- Task count: `{worklist.get('task_count', 0)}`", f"- Action type counts: `{json.dumps(worklist.get('action_type_counts', {}), ensure_ascii=False, sort_keys=True)}`", ""])
        for task in worklist.get("tasks", []):
            lines.append(
                "- `{}` / `{}` / `{}`: `{}` - {} evidence `{}`".format(
                    task.get("action_type"),
                    task.get("source_product_id"),
                    task.get("supplier_candidate_id") or "no_supplier",
                    task.get("status"),
                    task.get("instruction", ""),
                    task.get("evidence_path") or task.get("evidence") or "",
                )
            )
    if filename == "live_acceptance_checklist.md":
        lines.extend(["", "## Checklist", "", "- [ ] Shirley confirms live evidence is sufficient.", "- [ ] 老方 confirms any required 1688 or Dianxiaomi user action.", "- [ ] No secret values are present in artifacts.", "- [ ] Temu remains reference_only.", "- [ ] No publish action was executed."])
        rows = [row for row in result.get("acceptance_field_matrix", []) if row.get("status") != "pass"]
        lines.extend(["", "## Acceptance Field Matrix", ""])
        if not rows:
            lines.append("- All acceptance fields passed.")
        else:
            for row in rows[:80]:
                evidence = row.get("evidence") or {}
                lines.append(
                    "- `{}` / `{}` / `{}`: `{}` - {} evidence `{}`".format(
                        row.get("source_product_id"),
                        row.get("supplier_candidate_id") or "no_supplier",
                        row.get("criterion_id"),
                        row.get("status"),
                        row.get("reason"),
                        json.dumps(evidence, ensure_ascii=False, sort_keys=True),
                    )
                )
            if len(rows) > 80:
                lines.append(f"- Matrix truncated in markdown; full rows in result JSON: `{len(rows)}` rows.")
    return "\n".join(lines) + "\n"


def write_outputs(
    result: dict[str, Any],
    *,
    here: Path,
    out_dir: Path,
    result_path: Path,
    report_path: Path,
    operational_report_path: Path,
    task_intent_path: Path,
    search_strategy_path: Path,
    manual_review_worklist_path: Path,
    live_package_dir: Path,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    report_path.write_text(render_report(result), encoding="utf-8")
    operational_report_path.write_text(render_operational_decision_report(result), encoding="utf-8")
    task_intent_path.write_text(json.dumps(result.get("task_intent") or {}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    search_strategy_path.write_text(json.dumps(result.get("search_strategy_contract") or {}, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    result["artifacts_written"] = [
        str(result_path.relative_to(here)),
        str(report_path.relative_to(here)),
        str(operational_report_path.relative_to(here)),
        str(task_intent_path.relative_to(here)),
        str(search_strategy_path.relative_to(here)),
    ]
    if manual_review_worklist_path.exists():
        result["artifacts_written"].append(str(manual_review_worklist_path.relative_to(here)))
    payload_path = result.get("dianxiaomi_handoff", {}).get("handoff_payload_path")
    if payload_path:
        result["artifacts_written"].append(payload_path)
    for artifact_key in ("collection_queue_path", "preconfirm_result_path", "preconfirm_report_path"):
        artifact_path = result.get("dianxiaomi_handoff", {}).get(artifact_key)
        if artifact_path:
            result["artifacts_written"].append(artifact_path)
    for decision in result.get("decisions", []):
        contact = (decision.get("visual_evidence") or {}).get("contact_sheet_path")
        if contact:
            result["artifacts_written"].append(contact)
    if result["sources"] and result["supplier_candidates"] and result["decisions"]:
        live_package_dir.mkdir(parents=True, exist_ok=True)
        index = live_index(result, manual_review_worklist_path=str(manual_review_worklist_path.relative_to(here)))
        files = {
            "README.md": render_live_package_md(result, "README.md"),
            "live_delivery_report.md": render_live_package_md(result, "live_delivery_report.md"),
            "operational_decision_report.md": render_operational_decision_report(result),
            "live_delivery_summary.md": render_live_package_md(result, "live_delivery_summary.md"),
            "live_acceptance_checklist.md": render_live_package_md(result, "live_acceptance_checklist.md"),
            "manual_review_worklist.md": render_live_package_md(result, "manual_review_worklist.md"),
            "live_delivery_index.json": json.dumps(index, ensure_ascii=False, indent=2) + "\n",
        }
        for name, content in files.items():
            (live_package_dir / name).write_text(content, encoding="utf-8")
            result["artifacts_written"].append(str((live_package_dir / name).relative_to(here)))
        result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
