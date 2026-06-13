const stateUrl = "/api/state";
const selected = new Set();
const rowReviews = new Map();

const el = id => document.getElementById(id);
const text = value => (value === undefined || value === null || value === "" ? "—" : String(value));
const esc = value => text(value)
  .replaceAll("&", "&amp;")
  .replaceAll("<", "&lt;")
  .replaceAll(">", "&gt;")
  .replaceAll('"', "&quot;");

function showMessage(message) {
  const box = el("message");
  box.hidden = false;
  box.textContent = message;
}

function updateCollectButton() {
  el("collectBtn").disabled = selected.size === 0;
}

function card(label, value, note = "", href = "") {
  const valueHtml = href ? `<a href="${esc(href)}">${esc(value)}</a>` : esc(value);
  return `<article class="card"><div class="label">${label}</div><div class="value">${valueHtml}</div><div class="note">${esc(note)}</div></article>`;
}

function badge(value, kind = "") {
  return `<span class="pill ${kind}">${esc(value)}</span>`;
}

function renderSummary(summary, detailLinks = {}) {
  el("summary").innerHTML = [
    card("运营任务", summary.task_model || "高增长模型", summary.task_category || ""),
    card("Amazon 样本", summary.amazon_sample_count, "点击查看选品结果", detailLinks.amazon_results),
    card("Temu 参考", summary.temu_reference_only_count, "点击查看参考趋势；不采集", detailLinks.temu_results),
    card("1688 候选", summary.supplier_candidate_count, "图片召回货源"),
    card("待审核可采", summary.review_candidate_count, "用户勾选后进队列"),
    card("店小秘状态", summary.dianxiaomi_status_label || summary.dianxiaomi_status, "publish_attempted=false")
  ].join("");
}

function riskSummary(row) {
  const explanation = row.risk_business_explanation || {};
  const riskKind = row.risk_level === "high" ? "bad" : row.risk_flags.length ? "warn" : "good";
  const riskLabel = row.labels?.risk_level || row.risk_level;
  return `<div>${badge(riskLabel, riskKind)}</div>
    <div class="reason">${esc(explanation.why_high_risk || "请查看 Koko 风险分析。")}</div>
    <div class="sub">${esc(explanation.impact || "")}</div>
    <div class="sub"><a href="${esc(row.risk_detail_url)}" target="_blank" rel="noreferrer">查看 Koko 风险分析</a></div>
    <div class="sub">Amazon: ${esc(row.amazon_price_label)}<br>1688: ${esc(row.supplier_price_label)}</div>`;
}

function renderWorkflow(steps) {
  el("workflow").innerHTML = steps.map((step, index) => {
    const statusClass = step.status === "已完成" ? "done" : step.status === "当前步骤" ? "current" : step.status === "已阻断" ? "blocked-step" : "";
    return `<article class="step ${statusClass}">
      <div class="step-index">${index + 1}</div>
      <div><div class="step-label">${esc(step.label)}</div><div class="step-status">${esc(step.status)}</div></div>
    </article>`;
  }).join("");
}

function renderCollectSummary(summary) {
  el("collectSummary").innerHTML = [
    `<span>本次准备采集 <strong>${esc(summary.selected_count)}</strong> 个</span>`,
    `<span>已排除 <strong>${esc(summary.excluded_count)}</strong> 个</span>`,
    `<span>Temu 参考 <strong>${esc(summary.temu_reference_only_count)}</strong> 个，不允许采集</span>`,
    `<span>待复核 <strong>${esc(summary.pending_review_count)}</strong> 个，不进入采集</span>`,
    `<span>${esc(summary.message)}</span>`
  ].join("");
}

function imageCell(row) {
  const imgs = [];
  if (row.source_image_url) imgs.push(`<img class="thumb" src="${esc(row.source_image_url)}" alt="源商品图">`);
  if (row.supplier_image_url) imgs.push(`<img class="thumb" src="${esc(row.supplier_image_url)}" alt="1688货源图">`);
  const detail = row.image_detail_url ? `<div class="sub"><a href="${esc(row.image_detail_url)}" target="_blank" rel="noreferrer">查看大图对比</a></div>` : "";
  return `<div class="thumbs">${imgs.join("") || '<span class="sub">暂无图片</span>'}</div>${detail}`;
}

function candidateCell(row) {
  const groupSummary = row.candidate_group_size > 1
    ? `一品多候选说明：共 ${esc(row.candidate_group_size)} 个候选，当前第 ${esc(row.candidate_rank)}。`
    : "一品一候选。";
  return `<div>${row.product_url ? `<a href="${esc(row.product_url)}" target="_blank" rel="noreferrer">${esc(row.offer_id)}</a>` : esc(row.offer_id)}</div>
    <div class="sub">${esc(row.candidate_title)}</div>
    <div class="candidate-note">${groupSummary}</div>
    ${imageCell(row)}
    <details class="candidate-detail">
      <summary>查看候选说明 / 匹配依据</summary>
      <div>${esc(row.candidate_group_note)}</div>
      <div>候选排名：${esc(row.candidate_rank)} / ${esc(row.candidate_group_size)}</div>
      <div>${esc(row.match_basis)}</div>
      <div>${esc(row.candidate_decision_explanation)}</div>
      <div>${esc(row.province)}</div>
    </details>`;
}

function judgementCell(row, decisionLabel, policyLabel, eligibilityLabel) {
  const eligibilityClass = row.eligible ? "eligible" : "blocked";
  return `${badge(decisionLabel, row.eligible ? "good" : "warn")}<span class="tech">${esc(row.decision)}</span>${badge(row.labels?.visual_gate_status || row.visual_gate_status)}
    <div class="reason">${esc(row.match_reason)}</div>
    <div class="review-summary">
      ${riskSummary(row)}
      <div class="${eligibilityClass}">${esc(eligibilityLabel)}</div>
      <div class="sub">${esc(row.collection_eligibility_label)}</div>
      <div class="sub">${esc(policyLabel)} <span class="tech">${esc(row.listing_policy)}</span></div>
    </div>`;
}

function reviewPayload() {
  return Object.fromEntries(rowReviews.entries());
}

function setReview(id, patch) {
  const current = rowReviews.get(id) || {action: "review", reason: "", note: ""};
  const next = {...current, ...patch};
  rowReviews.set(id, next);
  if (next.action === "approve") selected.add(id);
  if (next.action !== "approve") selected.delete(id);
  updateCollectButton();
  renderCollectSummary({
    selected_count: selected.size,
    excluded_count: Math.max(rowReviews.size - selected.size, 0),
    temu_reference_only_count: Number(el("collectSummary").dataset.temuCount || 0),
    pending_review_count: [...rowReviews.values()].filter(review => review.action === "review").length,
    message: "不会发布，只进入店小秘草稿/预确认队列。"
  });
}

function renderRows(rows) {
  selected.clear();
  rowReviews.clear();
  const body = el("rows");
  body.innerHTML = rows.map(row => {
    const review = row.review || {action: row.selected ? "approve" : "review", reason: "", note: ""};
    rowReviews.set(row.id, review);
    if (row.selected) selected.add(row.id);
    const decisionLabel = row.labels?.decision || row.decision;
    const policyLabel = row.labels?.listing_policy || row.listing_policy;
    const eligibilityLabel = row.labels?.collection_eligibility || row.collection_eligibility_label;
    const disabled = row.eligible ? "" : "disabled";
    return `<tr class="${row.eligible ? "" : "disabled-row"}">
      <td><input type="checkbox" data-id="${esc(row.id)}" ${row.selected ? "checked" : ""} ${disabled}></td>
      <td><span class="platform">${esc(row.source_platform === "amazon" ? "Amazon" : "Temu")}</span><div class="sub">${esc(row.source_product_id)}</div></td>
      <td><div class="title">${esc(row.title_zh || row.title)}</div><div class="sub">英文原名：${esc(row.title_en || row.title)}</div><div class="sub">ASIN/ID: ${esc(row.asin || row.source_product_id)} ${row.amazon_source_url ? `· <a href="${esc(row.amazon_source_url)}" target="_blank" rel="noreferrer">Amazon 原产品</a>` : ""}</div></td>
      <td>${candidateCell(row)}</td>
      <td>${judgementCell(row, decisionLabel, policyLabel, eligibilityLabel)}</td>
      <td class="review-cell review-action-cell">
        <select data-review-id="${esc(row.id)}" ${disabled}>
          <option value="approve" ${review.action === "approve" ? "selected" : ""}>通过</option>
          <option value="reject" ${review.action === "reject" ? "selected" : ""}>不通过</option>
          <option value="review" ${review.action === "review" ? "selected" : ""}>待复核</option>
        </select>
        <select data-reason-id="${esc(row.id)}">
          <option value="" ${!review.reason ? "selected" : ""}>选择原因</option>
          <option value="potential_weak" ${review.reason === "potential_weak" ? "selected" : ""}>潜力偏弱</option>
          <option value="evidence_missing" ${review.reason === "evidence_missing" ? "selected" : ""}>证据不足</option>
          <option value="category_unclear" ${review.reason === "category_unclear" ? "selected" : ""}>类目不明确</option>
          <option value="manual_note" ${review.reason === "manual_note" ? "selected" : ""}>看备注</option>
        </select>
        <input data-note-id="${esc(row.id)}" value="${esc(review.note)}" placeholder="备注" maxlength="500">
      </td>
    </tr>`;
  }).join("");
  body.querySelectorAll("input[type=checkbox]").forEach(input => {
    input.addEventListener("change", event => {
      const id = event.currentTarget.dataset.id;
      setReview(id, {action: event.currentTarget.checked ? "approve" : "review"});
      const select = body.querySelector(`[data-review-id="${CSS.escape(id)}"]`);
      if (select) select.value = event.currentTarget.checked ? "approve" : "review";
    });
  });
  body.querySelectorAll("[data-review-id]").forEach(input => {
    input.addEventListener("change", event => {
      const id = event.currentTarget.dataset.reviewId;
      setReview(id, {action: event.currentTarget.value});
      const checkbox = body.querySelector(`input[type=checkbox][data-id="${CSS.escape(id)}"]`);
      if (checkbox) checkbox.checked = event.currentTarget.value === "approve";
    });
  });
  body.querySelectorAll("[data-reason-id]").forEach(input => {
    input.addEventListener("change", event => setReview(event.currentTarget.dataset.reasonId, {reason: event.currentTarget.value}));
  });
  body.querySelectorAll("[data-note-id]").forEach(input => {
    input.addEventListener("input", event => setReview(event.currentTarget.dataset.noteId, {note: event.currentTarget.value}));
  });
  updateCollectButton();
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(payload)
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.message || "请求失败");
  return data;
}

async function load() {
  const state = await fetch(stateUrl).then(response => response.json());
  renderSummary(state.summary, state.detail_links || {});
  renderWorkflow(state.workflow_steps || []);
  el("collectSummary").dataset.temuCount = state.collect_summary?.temu_reference_only_count || 0;
  renderCollectSummary(state.collect_summary || {});
  renderRows(state.rows);
  el("saveBtn").onclick = async () => {
    const data = await postJson("/api/approve", {selected_ids: [...selected], row_reviews: reviewPayload()});
    showMessage(`已保存 ${data.selected_ids.length} 行通过记录；不通过、待复核和不可采行不会进入队列。`);
  };
  el("collectBtn").onclick = async () => {
    if (selected.size === 0) {
      showMessage("请先勾选至少一行可采商品。");
      return;
    }
    const data = await postJson("/api/collect", {selected_ids: [...selected], row_reviews: reviewPayload(), live: false});
    showMessage(`已生成审核采集队列：${data.review_selected_count} 行。当前为 ${data.webui_collect_mode_label || data.webui_collect_mode}，publish_attempted=false。`);
  };
}

load().catch(error => showMessage(error.message));
