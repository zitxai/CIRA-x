// English view of the console for the submission. The console is bilingual by design and the Arabic
// site keeps it that way; ?lang=en drops the Arabic half of every label so the same page can be
// photographed for an English-only pack. Nothing about the data or the decisions changes.
const ENGLISH = new URLSearchParams(location.search).get("lang") === "en";
const ARABIC = /[\u0600-\u06FF]/;
let scrubTimer = null;
let observer = null;
function scrubToEnglish() {
  if (!ENGLISH) return;
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  const nodes = [];
  while (walker.nextNode()) nodes.push(walker.currentNode);
  for (const node of nodes) {
    if (!ARABIC.test(node.nodeValue)) continue;
    // drop the Arabic runs themselves, then the separators they leave behind
    let text = node.nodeValue
      .replace(/[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]+/g, "")
      .replace(/[·•|]\s*(?=[·•|]|$)/g, "")
      .replace(/^[\s·•|\-–—]+/, "")
      .replace(/[\s·•|\-–—]+$/, "")
      .replace(/\s{2,}/g, " ")
      .trim();
    if (/^[\s:·•|\-–—.,()]*$/.test(text)) text = "";
    node.nodeValue = text;
  }
  document.querySelectorAll("[placeholder]").forEach((el) => {
    if (ARABIC.test(el.getAttribute("placeholder") || "")) {
      el.setAttribute("placeholder", "Ask about the press, the worker, or the production line");
    }
  });
}
if (ENGLISH) {
  document.documentElement.lang = "en";
  document.documentElement.dir = "ltr";
  document.title = "CIRA X AI — operations console";
  document.addEventListener("DOMContentLoaded", () => {
    scrubToEnglish();
    setInterval(scrubToEnglish, 150);
    // the console re-renders on a poll, which can land after the last scrub. For the English
    // capture the page is frozen once it has drawn, so the scrubbed text is what is photographed.
    setTimeout(() => {
      for (let i = 1; i < 100000; i += 1) clearInterval(i);
      scrubToEnglish();
    }, 2500);
  });
}

const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
// Latin and numeric runs inside the Arabic page must keep their own order. bdi() escapes the
// value and isolates every such run, so a measurement cannot be reordered into "C82".
function bdi(s) {
  const str = String(s ?? "");
  if (!/[\u0600-\u06FF]/.test(str) && /[A-Za-z]/.test(str)) return "<bdi>" + esc(str) + "</bdi>";
  const held = [];
  let t = esc(s).replace(/&(?:[a-zA-Z]+|#\d+);/g, m => { held.push(m); return "\ue000" + (held.length - 1) + "\ue001"; });
  t = t.replace(/[A-Za-z0-9°%/:.+_\-×,'()~* ]+/g, m => {
    const lead = m.match(/^\s*/)[0], trail = m.match(/\s*$/)[0];
    let core = m.trim(), tail = "";
    while (core && ".,:'()".includes(core.slice(-1)) && !/\d$/.test(core)) { tail = core.slice(-1) + tail; core = core.slice(0, -1); }
    if (!core || !/[A-Za-z]/.test(core) || core.length < 2) return m;
    return lead + "<bdi>" + core + "</bdi>" + tail + trail;
  });
  return t.replace(/\ue000(\d+)\ue001/g, (_, i) => held[i]);
}
let OPERATOR_TOKEN = null;
let SESSION = null;
let CURRENT_DIGEST = null;
let CURRENT_ACTION = null;

function tile(id, value, unit) {
  const u = unit ? (/^[°%\/]/.test(unit) ? unit : " " + unit) : "";
  return `<div class="tile"><div class="id">${bdi(id)}</div>` +
    `<div class="val"><bdi>${esc(value)}<small>${esc(u)}</small></bdi></div></div>`;
}

let failures = 0;

async function state() {
  let s;
  try {
    s = await (await fetch("/api/state")).json();
    failures = 0;
    $("offline").hidden = true;
  } catch (err) {
    failures += 1;
    if (failures >= 3) $("offline").hidden = false;
    return;
  }
  const press = s.machines.find(m => m.id === "PRESS-01") || s.machines[0];
  const pump = s.machines.find(m => m.id === "PUMP-204");
  const worker = s.people[0], asset = s.assets[0], env = s.environment;
  $("scenario").innerHTML = '— <bdi>' + esc(s.scenario || "") + "</bdi>";
  $("kpis").innerHTML = `
    <div class="kpi"><b>${s.summary.connected_sources}</b><span><bdi>sources</bdi> · مصادر</span></div>
    <div class="kpi"><b>${s.summary.monitored_entities}</b><span><bdi>entities</bdi> · كيانات</span></div>
    <div class="kpi"><b>${(s.alerts||[]).length}</b><span><bdi>active events</bdi> · أحداث</span></div>
    <div class="kpi"><b>${s.tick}</b><span><bdi>tick</bdi> · نبضة</span></div>`;
  $("tiles").innerHTML =
    tile(press.id + " vib", press.vibration_mm_s, "mm/s") + tile(press.id + " temp", press.temperature_c, "°C") +
    tile(pump ? pump.id : "PUMP", pump ? pump.vibration_mm_s : "-", "mm/s") +
    tile(worker.id, worker.distance_to_press_m, "m to press") +
    tile("ENV-01 ambient", env.ambient_temperature_c, "°C") + tile(asset.id, asset.zone, "zone");
  const q = s.summary.connected_sources === 0 ? "stale" : "good";
  $("freshness").innerHTML = `<span class="status"><span class="dot neutral"></span>
    <bdi>data freshness: ${esc(q)} · simulated gateway · synthetic feed</bdi> · آخر تحديث <bdi>${esc(s.timestamp)}</bdi></span>`;
}

function chips(list, cls) {
  return (list || []).map(x => `<span class="chip ${cls || ""}"><bdi>${esc(x)}</bdi></span>`).join("");
}

async function analyze() {
  const a = await (await fetch(`/api/agent/analyze?lang=${ENGLISH ? "en" : "ar"}`, {method: "POST"})).json();
  $("evidence").innerHTML = evidenceChips(a) || '<span class="chip bad">لا يوجد دليل · no evidence</span>';
  $("evidence-note").innerHTML = bdi(a.confidence_basis || "");
  const rules = (a.rules_evaluated || []).map(r => `<li><code>${bdi(r)}</code></li>`).join("");
  const recs = (a.recommendations || []).map(r => `<li>${bdi(r)}</li>`).join("");
  $("reasoning").innerHTML = `
    <div class="step"><div class="what">قواعد فُحصت · rules evaluated</div><div class="why"><ul class="plain">${rules || "<li>none</li>"}</ul></div></div>
    <div class="step"><div class="what">ما استنتجه الوكيل · what it concluded</div><div class="why">${bdi(a.summary)}</div></div>
    <div class="step"><div class="what">ما أوصى به · recommended review</div><div class="why"><ul class="plain">${recs || "<li>لا شيء</li>"}</ul></div></div>
    <div class="step"><div class="what">ما التزم به · guardrail</div><div class="why">${bdi(a.guardrail)}</div></div>
    <div class="small muted"><bdi>trace ${esc(a.trace_id)} · snapshot ${esc(a.snapshot_id)} · priority ${esc(a.priority)}</bdi></div>`;

  if (a.abstained) {
    $("draft").innerHTML = `<div class="draft-card" style="border-color:rgba(255,77,94,.6);background:rgba(255,77,94,.08)">
      <h3>لا مسودة · <bdi>abstained</bdi></h3>
      <div class="small">${bdi(a.summary)}</div>
      <div class="small muted" style="margin-top:8px">ما يساعد · <bdi>what would help:</bdi> <bdi>${esc((a.abstention || {}).what_would_help || "")}</bdi></div>
      <div class="small muted">الحواجز · <bdi>blocking:</bdi> <bdi>${esc(((a.abstention || {}).blocking || []).join(", "))}</bdi></div>
    </div>`;
    $("evidence").innerHTML = '<span class="chip bad">لا أدلة موثوقة · no trustworthy evidence</span>';
    await trust();
    return;
  }
  const act = a.proposed_action;
  CURRENT_ACTION = act ? act.id : null;
  // the stored draft stays English (it is the record); the reader gets it in their language, with the
  // stored text kept beside it so nothing is hidden from the person who signs it off
  const draftTitle = act && (act.title_localized || act.title);
  const draftBody = act && (act.description_localized || act.description);
  const draftStored = act && act.title_localized
    ? `<div class="small muted" style="margin-top:6px">${bdi(act.title)} · <bdi>${esc(act.description)}</bdi></div>`
    : "";
  $("draft").innerHTML = act ? `
    <div class="draft-card">
      <h3>${bdi(draftTitle)}</h3>
      <div class="small muted">${bdi(draftBody)}</div>
      ${draftStored}
      <div class="small" style="margin-top:8px">المالك · الدور المسؤول · <bdi>owner role: <b>${esc(act.owner_role)}</b></bdi></div>
      <div class="small">الحالة · <bdi>status: <b>${esc(act.status)}</b></bdi></div>
      <div class="small"><bdi>side effects executed: <b>${act.side_effects_executed ? "yes" : "no"}</b></bdi></div>
      <div class="actions">
        <button class="primary" data-action="approve">اعتماد · <bdi>Approve</bdi></button>
        <button class="ghost" data-action="reject">رفض · <bdi>Reject</bdi></button>
      </div>
      <div class="note" id="decision-note">لا شيء يُنفَّذ تلقائياً · <bdi>nothing executes automatically</bdi></div>
    </div>` : '<div class="small muted">لا توجد مسودة · no draft</div>';
  await trust();
}

function chainWords(chain) {
  const m = /over (\d+) entries/.exec(chain.message || "");
  const n = m ? Number(m[1]) : null;
  if (n === 0) return "no decision recorded yet; the chain starts with the first one";
  if (n === null) return chain.message || "";
  return "chain intact over " + n + " entries; any edit to a decision or to the evidence it was bound to breaks it";
}

async function trust() {
  const t = await (await fetch("/api/audit/state")).json();
  const pending = (t.pending || []).find(p => p.action_id === CURRENT_ACTION) || (t.pending || [])[0];
  CURRENT_DIGEST = pending ? pending.evidence_digest : null;
  $("trust").innerHTML =
    tile("evidence digest", CURRENT_DIGEST ? CURRENT_DIGEST.slice(0, 24) + "…" : "—", "") +
    tile("audit chain", t.chain.ok ? "intact" : "broken", chainWords(t.chain)) +
    tile("approver", (t.approvers && t.approvers.length) ? t.approvers.join(", ") : "none yet", "role: shift_supervisor");
  $("decisions").innerHTML = (t.decisions || []).map(d => `
    <tr><td><bdi>${esc(d.decided_at)}</bdi></td><td><bdi>${esc(d.decision)}</bdi></td><td><bdi>${esc(d.actor_id)}</bdi></td>
    <td><bdi>${esc(d.role)}</bdi></td><td><code><bdi>${esc(d.evidence_digest)}</bdi></code></td></tr>`).join("")
    || '<tr><td colspan="5" class="muted">لا قرارات بعد · no decisions recorded yet</td></tr>';
}

async function signIn() {
  if (SESSION) return true;
  const credential = window.prompt("operator credential · بيانات اعتماد المشغّل");
  if (!credential) return false;
  const res = await fetch("/api/auth/login", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({credential: credential})});
  const body = await res.json();
  if (!res.ok) { $("decision-note").innerHTML = "رفض تسجيل الدخول · <bdi>sign-in refused:</bdi> <bdi>" + esc((body.reasons || [body.error]).join("; ")) + "</bdi>"; return false; }
  SESSION = body.session_token;
  OPERATOR_TOKEN = body.actor_id;
  await trust();
  return true;
}

async function decide(decision) {
  if (!await signIn()) return;
  const res = await fetch("/api/agent/approve", {
    method: "POST",
    headers: {"Content-Type": "application/json", "Authorization": "Bearer " + SESSION},
    body: JSON.stringify({action_id: CURRENT_ACTION, evidence_digest: CURRENT_DIGEST})
  });
  const body = await res.json();
  $("decision-note").innerHTML = res.ok
    ? (body.idempotent_replay ? "قرار مسجّل سابقاً · <bdi>replay is idempotent</bdi>" : "سُجِّل القرار · <bdi>decision recorded: " + esc(decision) + "</bdi>")
    : "مرفوض · <bdi>refused:</bdi> <bdi>" + esc((body.reasons || [body.error]).join("; ")) + "</bdi>";
  await trust();
}

function evidenceChips(a) {
  const detail = a.evidence_detail || [];
  if (detail.length) {
    return detail.map(e => {
      const text = (e.value === null || e.value === undefined)
        ? e.raw
        : `${e.sensor} ${e.value}${e.unit || ""}` +
          (e.threshold === null || e.threshold === undefined ? "" : ` ≥ ${e.threshold}`);
      return `<span class="chip ${e.crossed ? "bad" : ""}"><bdi>${esc(text)}</bdi></span>`;
    }).join("");
  }
  return chips(a.evidence);
}

async function ask() {
  const box = $("ask-input");
  const question = (box.value || "").trim();
  if (!question) return;
  $("ask-answer").innerHTML = '<span class="muted">…</span>';
  let payload;
  try {
    payload = await (await fetch("/api/task/answer", {method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({message: question})})).json();
  } catch (err) {
    $("ask-answer").innerHTML = "<bdi>the agent did not answer</bdi> · لم يجب الوكيل";
    return;
  }
  const result = payload.result || {};
  const incident = payload.incident || {};
  const steps = (result.steps || []).map((s, i) => `
    <tr>
      <td class="muted">${i + 1}</td>
      <td><bdi>${esc(s.tool || "")}</bdi>${s.args && s.args.entity_id ? ` <span class="muted">${esc(s.args.entity_id)}</span>` : ""}</td>
      <td>${s.allowed ? '<span class="chip ok"><bdi>allowed</bdi></span>' : '<span class="chip bad"><bdi>refused</bdi></span>'}</td>
      <td class="small muted"><bdi>${esc(s.why || "")}</bdi></td>
    </tr>`).join("");
  const cites = (result.citations || []).map(c => `
    <li><bdi>${esc(c.entity)}.${esc(c.field)} = ${esc(String(c.value))}</bdi>
      <span class="muted">← ${esc(c.source || "")} · ${esc(c.at || "")}</span></li>`).join("");
  $("ask-answer").innerHTML = `
    <div class="step"><div class="what">الجواب · answer</div>
      <div class="why" style="white-space:pre-wrap">${bdi(result.answer || "")}</div></div>
    <div class="chips" style="margin-top:8px">
      ${result.abstained
        ? `<span class="chip bad"><bdi>abstained · ${esc(result.stopped_because || "")}</bdi></span>`
        : '<span class="chip ok"><bdi>answered from evidence</bdi> · جواب من الأدلة</span>'}
      <span class="chip"><bdi>${(result.steps || []).length} gated steps</bdi> · خطوات</span>
      <span class="chip"><bdi>${(result.citations || []).length} citations</bdi> · مصادر</span>
      <a class="chip" target="_blank" rel="noopener" href="/record?lang=ar&id=${encodeURIComponent(incident.id || "")}"><bdi>سجل السؤال · the record of this question</bdi></a>
    </div>
    <table style="margin-top:10px">
      <thead><tr><th>#</th><th>الأداة ·<bdi> tool</bdi></th><th>الحكم ·<bdi> verdict</bdi></th><th><bdi>why</bdi></th></tr></thead>
      <tbody>${steps || '<tr><td colspan="4" class="muted">no step ran</td></tr>'}</tbody>
    </table>
    <div class="small" style="margin-top:8px"><bdi>Citations</bdi> · المصادر
      <ul class="plain small">${cites || '<li class="muted">none</li>'}</ul></div>`;
  await loadIncidents();
}

async function loadIncidents() {
  let data;
  try { data = await (await fetch("/api/incidents")).json(); } catch (err) { return; }
  const rows = (data.incidents || []).map(i => `
    <tr>
      <td class="small muted">${esc((i.created_at || "").replace("T", " ").slice(0, 19))}</td>
      <td class="small"><a target="_blank" rel="noopener" href="/record?lang=ar&id=${encodeURIComponent(i.id || "")}">${bdi((i.question || "").slice(0, 90))}</a></td>
      <td class="small">${i.abstained ? '<span class="chip bad"><bdi>abstained</bdi></span>'
                                     : '<span class="chip ok"><bdi>answered</bdi></span>'}</td>
      <td class="small">${esc(i.decision || "pending")}${i.decided_by ? ` · ${esc(i.decided_by)}` : ""}</td>
    </tr>`).join("");
  const body = $("incidents");
  if (body) body.innerHTML = rows || '<tr><td colspan="4" class="muted">لا حوادث بعد · no incidents yet</td></tr>';
  const note = $("incidents-note");
  if (note) note.innerHTML = `<bdi>${(data.incidents || []).length} recorded · synthetic data only · the record is written by the agent, not by the page</bdi>`;
}

async function reason() {
  try {
    const r = await (await fetch("/api/agent/reason", {method: "POST",
      headers: {"Content-Type": "application/json"}, body: JSON.stringify({})})).json();
    const m = r.model || {};
    $("model-meta").innerHTML = "<bdi>— " + esc(`${r.mode} · ${m.model || "deterministic"} · ${m.latency_ms ? m.latency_ms + " ms" : "no model call"}`) + "</bdi>";
    $("model-calls").innerHTML = `<table><thead><tr><th>الأداة · tool</th><th>الوسائط · arguments</th>
      <th>القرار · gate</th><th>السبب · reason</th></tr></thead><tbody>` +
      (r.calls || []).map(c => `<tr><td><code><bdi>${esc(c.tool)}</bdi></code></td>
        <td><code><bdi>${esc(JSON.stringify(c.args || {}))}</bdi></code></td>
        <td>${c.allowed ? '<span class="chip ok"><bdi>allowed</bdi></span>' : '<span class="chip bad"><bdi>refused</bdi></span>'}</td>
        <td class="muted"><bdi>${esc((c.reasons || []).join("; "))}</bdi></td></tr>`).join("") +
      `</tbody></table><div class="small muted" style="margin-top:8px"><bdi>${esc(m.note || "")}</bdi></div>`;
  } catch (e) {
    $("model-calls").textContent = "model planner unavailable";
  }
}

async function loadScenarios() {
  try {
    const r = await (await fetch("/api/scenarios")).json();
    $("scenario-select").innerHTML = (r.scenarios || [])
      .map(s => `<option value="${esc(s)}" ${s === r.current ? "selected" : ""}>${bdi(s)}</option>`).join("");
  } catch (e) { /* the toolbar is a convenience, not the demo */ }
}

async function runScenario() {
  const scenario = $("scenario-select").value;
  await fetch("/api/scenario", {method: "POST", headers: {"Content-Type": "application/json"},
    body: JSON.stringify({scenario: scenario})});
  $("toolbar-note").innerHTML = "السيناريو: <bdi>" + esc(scenario) + "</bdi> · <bdi>synthetic</bdi>";
  await state(); await analyze(); await reason();
}

async function resetDemo() {
  await fetch("/api/demo/reset", {method: "POST", headers: {"Content-Type": "application/json"}, body: "{}"});
  $("toolbar-note").innerHTML = "أُعيد الضبط · <bdi>reset to a clean plant</bdi>";
  await loadScenarios();
  await loadIncidents(); await state(); await analyze(); await reason();
}

function retry() { failures = 0; $("offline").hidden = true; loadScenarios(); state(); analyze(); reason(); }

document.addEventListener("click", (event) => {
  const action = event.target && event.target.getAttribute && event.target.getAttribute("data-action");
  if (action === "approve") decide("approved");
  else if (action === "reject") decide("rejected");
});
$("btn-retry").addEventListener("click", retry);
$("btn-run").addEventListener("click", runScenario);
$("btn-reset").addEventListener("click", resetDemo);
$("btn-ask").addEventListener("click", ask);
$("ask-input").addEventListener("keydown", (event) => { if (event.key === "Enter") ask(); });

async function boot() {
  // The console opens on the demonstration scenario so a visitor sees the full
  // evidence -> draft -> approval flow instead of an idle plant. The scenario is
  // named in the toolbar, and every value on the page stays synthetic.
  await loadScenarios();
  const sel = $("scenario-select");
  const wanted = new URLSearchParams(location.search).get("scenario")
    || (sel.value === "normal" ? "machine_condition_anomaly" : sel.value);
  if (wanted && wanted !== sel.value) {
    try {
      await fetch("/api/scenario", {method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({scenario: wanted})});
      sel.value = wanted;
    } catch (e) { /* keep the current scenario if the switch fails */ }
  }
  $("toolbar-note").innerHTML = "السيناريو: <bdi>" + esc(sel.value) + "</bdi> · <bdi>synthetic</bdi>";
  await state(); await analyze(); await reason();
  // ?q= asks the question on load, so a juror's link opens on a worked answer.
  const preset = new URLSearchParams(location.search).get("q");
  if (preset) {
    $("ask-input").value = preset;
    await ask();
  }
}
boot();
setInterval(state, 1500);
