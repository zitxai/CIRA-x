/* The record page: one question, what it stood on, what the agent said, who signed it.
   It reads the same incident record the agent answers past questions from, and it renders it as it
   is stored. It adds nothing and hides nothing: a refusal is shown as a refusal, a missing reading as
   missing, and an unsigned record says so. */
(() => {
  "use strict";

  const params = new URLSearchParams(location.search);
  const LANG = params.get("lang") === "ar" ? "ar" : "en";
  const ID = params.get("id") || "";

  const L = {
    en: {
      dir: "ltr",
      tagline: "RECORD OF A QUESTION",
      sim: "simulation",
      factory: "the plant",
      console: "the console",
      other: "عربي",
      loading: "Reading the record…",
      missing: "There is no record with that id on this host.",
      question: "The question",
      asked: "asked",
      surface: "came through",
      entity: "about",
      noEntity: "not about one entity",
      snapshot: "snapshot",
      verdict: "The verdict",
      answeredFrom: (n) => `Answered, and it stood on ${n} reading${n === 1 ? "" : "s"}.`,
      answeredNoReadings: "Answered from the record itself, not from a device.",
      refused: "Refused, and it said why.",
      blockedBy: "What stopped it",
      said: "What the agent said",
      noAnswer: "It gave no answer.",
      readings: "What the answer stood on",
      readingsNote: "Every reading here comes from the simulated plant, with the device it came from and the moment it was read.",
      noReadings: "This answer cites no readings. It was built from earlier records, or from the site model.",
      colEntity: "entity", colField: "field", colValue: "value", colSource: "device", colAt: "read at",
      road: "The road it took",
      allowed: "allowed", refusedStep: "refused", why: "why",
      approval: "The approval",
      pending: "No one has signed this record. Nothing was executed, and nothing will be without a named person holding the approval role.",
      approved: "approved", refusedDecision: "refused",
      by: "signed by", at: "signed at",
      fingerprint: "The record's own fingerprint",
      fingerprintNote: "The digest was taken when the record was written, over the question, the readings, the steps and the answer. An edit to any of them no longer matches it.",
      graph: "the site model the answer was built on",
      listTitle: "Recent records",
      listLead: "Every question put to this demo is written here. Open one to read what it stood on.",
      listEmpty: "No question has been put to this demo yet.",
      back: "all records",
      simNote: "This plant is a simulation. No device, site or customer is connected.",
      open: "open",
      answeredShort: "answered", refusedShort: "refused",
    },
    ar: {
      dir: "rtl",
      tagline: "سِجِل سؤال",
      sim: "محاكاة",
      factory: "المصنع",
      console: "اللوحة",
      other: "English",
      loading: "أقرأ السجل…",
      missing: "لا يوجد سجل بهذا المعرّف على هذا المضيف.",
      question: "السؤال",
      asked: "وُجّه في",
      surface: "جاء من",
      entity: "عن",
      noEntity: "ليس عن كيان واحد",
      snapshot: "اللقطة",
      verdict: "الحكم",
      answeredFrom: (n) => `أُجيب، وقد وقف على ${n} قراءة.`,
      answeredNoReadings: "أُجيب من السجل نفسه، لا من جهاز.",
      refused: "رُفض، وقد قال لماذا.",
      blockedBy: "ما أوقفه",
      said: "ما قاله الوكيل",
      noAnswer: "لم يعطِ جواباً.",
      readings: "ما وقف عليه الجواب",
      readingsNote: "كل قراءة هنا من المصنع المحاكى، ومعها الجهاز الذي جاءت منه واللحظة التي قُرئت فيها.",
      noReadings: "هذا الجواب لا يستشهد بقراءات. بُني من سجلات سابقة أو من نموذج الموقع.",
      colEntity: "الكيان", colField: "الحقل", colValue: "القيمة", colSource: "الجهاز", colAt: "قُرئت في",
      road: "الطريق الذي سلكه",
      allowed: "مسموح", refusedStep: "مرفوض", why: "لماذا",
      approval: "الاعتماد",
      pending: "لا أحد وقّع هذا السجل. لم يُنفَّذ شيء، ولن يُنفَّذ بدون شخص باسمه يحمل دور الاعتماد.",
      approved: "معتمد", refusedDecision: "مرفوض",
      by: "وقّعه", at: "وُقّع في",
      fingerprint: "بصمة السجل نفسه",
      fingerprintNote: "أُخذت البصمة لحظة كتابة السجل، على السؤال والقراءات والخطوات والجواب. أي تعديل في واحد منها لم يعد يطابقها.",
      graph: "نموذج الموقع الذي بُني عليه الجواب",
      listTitle: "أحدث السجلات",
      listLead: "كل سؤال يُوجَّه إلى هذا العرض يُكتب هنا. افتح واحداً لتقرأ ما وقف عليه.",
      listEmpty: "لم يُوجَّه أي سؤال إلى هذا العرض بعد.",
      back: "كل السجلات",
      simNote: "هذا المصنع محاكاة. لا جهاز ولا موقع ولا عميل متصل.",
      open: "افتح",
      answeredShort: "أُجيب", refusedShort: "رُفض",
    },
  }[LANG];

  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;").replace(/'/g, "&#39;");

  const TZ = "Africa/Cairo";
  function when(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return esc(iso);
    const cairo = d.toLocaleString("en-GB", { timeZone: TZ, hour12: false,
      year: "numeric", month: "2-digit", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
    const utc = d.toISOString().replace("T", " ").slice(0, 19) + "Z";
    return `${esc(cairo)} <span class="tz">Cairo · ${esc(utc)} UTC</span>`;
  }

  function paintShell() {
    document.documentElement.lang = LANG;
    document.documentElement.dir = L.dir;
    document.getElementById("tagline").textContent = L.tagline;
    document.getElementById("sim").textContent = L.sim;
    document.getElementById("to-factory").textContent = L.factory;
    document.getElementById("to-console").textContent = L.console;
    const other = document.getElementById("lang");
    other.textContent = L.other;
    other.href = `?lang=${LANG === "ar" ? "en" : "ar"}${ID ? "&id=" + encodeURIComponent(ID) : ""}`;
  }

  function verdictBadge(inc, short) {
    const ok = !inc.abstained;
    const label = short ? (ok ? L.answeredShort : L.refusedShort) : (ok ? L.approved : L.refusedDecision);
    return `<span class="pill ${ok ? "ok" : "stop"}">${esc(label)}</span>`;
  }

  function renderOne(inc) {
    const readings = Array.isArray(inc.readings) ? inc.readings : [];
    const steps = Array.isArray(inc.steps) ? inc.steps : [];
    const blocking = Array.isArray(inc.blocking) ? inc.blocking : [];
    const verdictLine = inc.abstained
      ? L.refused
      : (readings.length ? L.answeredFrom(readings.length) : L.answeredNoReadings);

    const readingsTable = readings.length ? `
      <table class="t">
        <thead><tr><th>${L.colEntity}</th><th>${L.colField}</th><th>${L.colValue}</th><th>${L.colSource}</th><th>${L.colAt}</th></tr></thead>
        <tbody>${readings.map((r) => `<tr>
          <td class="mono">${esc(r.entity)}</td>
          <td class="mono">${esc(r.field)}</td>
          <td class="mono v">${esc(r.value)}</td>
          <td class="mono">${esc(r.source)}</td>
          <td class="small">${when(r.at)}</td>
        </tr>`).join("")}</tbody>
      </table>` : `<p class="muted">${esc(L.noReadings)}</p>`;

    const stepsList = steps.length ? `<ol class="road">${steps.map((s) => `
      <li class="${s.allowed ? "ok" : "stop"}">
        <div class="row1"><b class="mono">${esc(s.tool)}</b>
          <span class="pill ${s.allowed ? "ok" : "stop"}">${esc(s.allowed ? L.allowed : L.refusedStep)}</span></div>
        <div class="small muted">${esc(L.why)}: ${esc(s.why || "—")}</div>
        ${(s.reasons && s.reasons.length) ? `<div class="small reason">${s.reasons.map(esc).join(" · ")}</div>` : ""}
      </li>`).join("")}</ol>` : "";

    const approval = inc.decision && inc.decision !== "pending" ? `
      <div class="row1">${verdictBadge({ abstained: inc.decision !== "approved" })}</div>
      <p class="small"><b>${esc(L.by)}:</b> <span class="mono">${esc(inc.decided_by || "—")}</span></p>
      <p class="small"><b>${esc(L.at)}:</b> ${when(inc.decided_at)}</p>`
      : `<p class="muted">${esc(L.pending)}</p>`;

    document.getElementById("rec").innerHTML = `
      <div class="head">
        <div>
          <h1 class="mono">${esc(inc.id)}</h1>
          <p class="sub">${esc(L.question)} · ${when(inc.created_at)}</p>
        </div>
        <div class="head-right">
          ${verdictBadge(inc, true)}
          <a class="small" href="?lang=${LANG}">${esc(L.back)}</a>
        </div>
      </div>

      <blockquote class="q" dir="auto">${esc(inc.question)}</blockquote>
      <p class="small muted">
        ${esc(L.surface)}: <span class="mono">${esc(inc.surface || "—")}</span> ·
        ${esc(L.entity)}: <span class="mono">${esc(inc.entity || L.noEntity)}</span> ·
        ${esc(L.snapshot)}: <span class="mono">${esc(inc.snapshot_id || "—")}</span>
      </p>

      <section class="panel">
        <h2>${esc(L.verdict)}</h2>
        <p class="verdict">${esc(verdictLine)}</p>
        ${blocking.length ? `<p class="small"><b>${esc(L.blockedBy)}:</b> ${blocking.map(esc).join(" · ")}</p>` : ""}
        ${inc.stopped_because ? `<p class="small mono">${esc(inc.stopped_because)}</p>` : ""}
        <h3>${esc(L.said)}</h3>
        ${inc.answer ? `<div class="answer" dir="auto">${esc(inc.answer)}</div>` : `<p class="muted">${esc(L.noAnswer)}</p>`}
      </section>

      <section class="panel">
        <h2>${esc(L.readings)}</h2>
        <p class="small muted">${esc(L.readingsNote)}</p>
        ${readingsTable}
      </section>

      ${steps.length ? `<section class="panel"><h2>${esc(L.road)}</h2>${stepsList}</section>` : ""}

      <section class="panel">
        <h2>${esc(L.approval)}</h2>
        ${approval}
      </section>

      <section class="panel">
        <h2>${esc(L.fingerprint)}</h2>
        <p class="small"><span class="mono">${esc(inc.digest)}</span></p>
        <p class="small muted">${esc(L.fingerprintNote)}</p>
        <p class="small"><b>${esc(L.graph)}:</b> <span class="mono">${esc(inc.graph_version)}</span></p>
        <p class="small muted">${esc(L.simNote)}</p>
      </section>`;
  }

  function renderList(rows) {
    const body = rows.length ? `<ul class="list">${rows.map((r) => `
      <li>
        <a href="?lang=${LANG}&amp;id=${encodeURIComponent(r.id)}">
          <span class="pill ${r.abstained ? "stop" : "ok"}">${esc(r.abstained ? L.refusedShort : L.answeredShort)}</span>
          <span class="qline" dir="auto">${esc(r.question)}</span>
          <span class="small muted mono">${esc(r.id)}</span>
          <span class="small muted">${when(r.created_at)}</span>
        </a>
      </li>`).join("")}</ul>` : `<p class="muted">${esc(L.listEmpty)}</p>`;

    document.getElementById("rec").innerHTML = `
      <h1>${esc(L.listTitle)}</h1>
      <p class="lead">${esc(L.listLead)}</p>
      ${body}
      <p class="small muted">${esc(L.simNote)}</p>`;
  }

  async function main() {
    paintShell();
    try {
      if (ID) {
        const r = await fetch(`/api/incidents/${encodeURIComponent(ID)}`, { cache: "no-store" });
        if (r.status === 404) {
          document.getElementById("rec").innerHTML = `<p class="lead">${esc(L.missing)}</p>
            <p><a href="?lang=${LANG}">${esc(L.back)}</a></p>`;
          return;
        }
        if (!r.ok) throw new Error(`record read failed: ${r.status}`);
        const data = await r.json();
        renderOne(data.incident);
      } else {
        const r = await fetch("/api/incidents", { cache: "no-store" });
        if (!r.ok) throw new Error(`record list failed: ${r.status}`);
        const data = await r.json();
        renderList(Array.isArray(data.incidents) ? data.incidents : []);
      }
    } catch (err) {
      document.getElementById("rec").innerHTML =
        `<p class="lead">${esc(LANG === "ar" ? "لم أستطع قراءة السجل الآن." : "I could not read the record just now.")}</p>`;
    }
  }

  main();
})();
