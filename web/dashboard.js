/* The plant dashboard: what is true now, read from the model on every poll.
   Every number on this page comes from /api/state; nothing is typed into the page. A reading that is
   missing is shown as missing, and every reading carries the device it came from and the moment it was
   read, because the agent's answer has to point at something the visitor can see. */
(() => {
  "use strict";
  const $ = (id) => document.getElementById(id);
  const TZ = "Africa/Cairo";
  const BREAK_ROOM = "BREAK-ROOM";

  const esc = (s) => String(s == null ? "" : s)
    .replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");

  function clock(iso) {
    if (!iso) return "—";
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return "—";
    const cairo = d.toLocaleString("en-GB", { timeZone: TZ, hour12: false,
      day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });
    return `${cairo} · ${d.toISOString().slice(11, 19)}Z`;
  }

  function ago(seconds) {
    if (seconds == null || Number.isNaN(Number(seconds))) return "—";
    const s = Math.max(0, Math.round(Number(seconds)));
    if (s < 60) return s + " ث";
    if (s < 3600) return Math.round(s / 60) + " د";
    return (Math.round(s / 360) / 10) + " س";
  }

  function deviceTime(state, device) {
    const row = (state.telemetry || []).find((t) => t.source_id === device);
    return row ? row.timestamp : null;
  }

  function machineOut(m) {
    const th = m.thresholds || {};
    const out = [];
    if (th.vibration_mm_s != null && m.vibration_mm_s > th.vibration_mm_s) out.push("vibration");
    if (th.temperature_c != null && m.temperature_c > th.temperature_c) out.push("temperature");
    if (th.current_a != null && m.current_a > th.current_a) out.push("current");
    return out;
  }

  function render(state) {
    const people = state.workforce || [];
    const onSite = people.filter((p) => p.present || p.on_site);
    const working = onSite.filter((p) => p.zone !== BREAK_ROOM);
    const off = people.filter((p) => !(p.present || p.on_site));
    const machines = state.machines || [];
    const outOfLine = machines.filter((m) => machineOut(m).length);

    $("clock").textContent = clock(state.timestamp);
    $("k-onsite").textContent = onSite.length;
    $("k-onsite-sub").textContent = "من " + people.length + " على الوردية";
    $("k-working").textContent = working.length;
    $("k-working-sub").textContent = "على الموقع وليس في الاستراحة";
    $("k-offsite").textContent = off.length;
    $("k-offsite-sub").textContent = off.length ? off.map((p) => p.name).join("، ") : "لا أحد خارج الموقع";
    $("k-out").textContent = outOfLine.length;
    $("k-out-sub").textContent = outOfLine.length ? outOfLine.map((m) => m.id).join("، ") : "كل المعدات داخل حد العرض";
    $("read").textContent = "قُرئ من النموذج في " + clock(state.timestamp) + " · لقطة " + (state.snapshot_id || "—")
      + " · " + (state.scenario || "normal") + " · كل الأرقام محاكاة.";

    $("workers").innerHTML = people.map((p) => {
      const zone = (state.zones || []).find((z) => z.id === p.zone);
      const zoneName = zone ? (zone.ar + " · " + zone.en) : p.zone;
      const reading = deviceTime(state, p.device);
      const state_ = (p.present || p.on_site) ? (p.zone === BREAK_ROOM ? "في الاستراحة" : "يعمل") : "خارج الموقع";
      return `<tr>
        <td><b>${esc(p.name)}</b> <span class="mono muted">${esc(p.id)}</span></td>
        <td class="small">${esc(p.role_ar || p.role || "")}</td>
        <td>${esc(zoneName)}</td>
        <td class="mono">${esc(ago(p.time_in_zone_s))}</td>
        <td class="small">${esc(state_)} — ${esc(p.activity_ar || p.activity || "—")}</td>
        <td class="mono">${esc(p.device)}</td>
        <td class="small mono">${reading ? clock(reading) : "لا قراءة"}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="7" class="muted">لا أحد على الوردية</td></tr>`;

    $("effort").innerHTML = people.map((p) => {
      const reading = deviceTime(state, p.device);
      const attention = (p.attention_pct == null) ? "—" : Number(p.attention_pct).toFixed(1) + "%";
      const fatigue = (p.fatigue_signal_pct == null) ? "—" : Number(p.fatigue_signal_pct).toFixed(1) + "%";
      return `<tr>
        <td><b>${esc(p.name)}</b> <span class="mono muted">${esc(p.id)}</span></td>
        <td class="mono">${esc(attention)}</td>
        <td class="mono">${esc(fatigue)}</td>
        <td class="mono">${esc(p.device)}</td>
        <td class="small mono">${reading ? clock(reading) : "لا قراءة"}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="5" class="muted">لا قراءة</td></tr>`;

    $("machines").innerHTML = machines.map((m) => {
      const th = m.thresholds || {};
      const out = machineOut(m);
      const thText = [th.vibration_mm_s != null ? th.vibration_mm_s + " مم/ث" : null,
                      th.temperature_c != null ? th.temperature_c + " °م" : null,
                      th.current_a != null ? th.current_a + " أ" : null].filter(Boolean).join(" · ");
      return `<tr class="${out.length ? "out" : ""}">
        <td><b>${esc(m.name)}</b> <span class="mono muted">${esc(m.id)}</span></td>
        <td class="small">${esc(m.status)}</td>
        <td class="mono">${esc(m.vibration_mm_s)} مم/ث</td>
        <td class="mono">${esc(m.temperature_c)} °م</td>
        <td class="mono">${esc(m.current_a)} أ</td>
        <td class="small mono">${esc(thText)}</td>
        <td class="small">${out.length ? out.join(" · ") : "داخل الحد"}</td>
      </tr>`;
    }).join("") || `<tr><td colspan="7" class="muted">لا معدات</td></tr>`;

    const events = (state.events || []).slice(-5).reverse();
    $("events").innerHTML = events.map((e) => `<li>
      <span class="mono muted">${esc(clock(e.timestamp))}</span>
      <b>${esc(e.event_key || "")}</b>
      <span class="mono">${esc(e.entity_id || "")}</span>
      <span class="muted small">${esc(e.source_id || "")}</span>
    </li>`).join("") || `<li class="muted">لا حدث في هذه اللحظة</li>`;

    $("foot").textContent = "هذه اللوحة تقرأ نموذج محاكاة كاملاً: لا جهاز ولا موقع ولا عميل متصل. "
      + "الأرقام تتغير كل ثانية، وكل صف يحمل الجهاز والوقت الذي جاء منه.";
  }

  async function poll() {
    try {
      const state = await (await fetch("/api/state", { cache: "no-store" })).json();
      render(state);
    } catch (err) {
      $("read").textContent = "انقطع الاتصال بالخدمة الآن؛ لا أرقام تُعرض بدل أرقام قديمة.";
    }
  }

  function answerCard(d) {
    const ok = !d.abstained;
    const box = $("answer");
    box.innerHTML = `
      <div class="card ${ok ? "ok" : "stop"}">
        <div class="card-head">${ok ? "جواب من الأدلة" : "رفض، وقال لماذا"} · ${ok ? "answered" : "refused"}</div>
        <div class="card-body">${esc(d.answer || "")}</div>
        ${d.incident_id ? `<a class="card-foot" href="/record?id=${encodeURIComponent(d.incident_id)}">سجل هذه الإجابة · the record of this answer</a>` : ""}
      </div>`;
  }

  async function ask(text) {
    const q = (text || $("q").value || "").trim();
    if (!q) return;
    $("send").disabled = true;
    $("answer").innerHTML = '<div class="card"><div class="card-body muted">الوكيل يقرأ اللوحة…</div></div>';
    try {
      const res = await fetch("/api/agent/chat", {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ message: q }),
      });
      answerCard(await res.json());
    } catch (err) {
      $("answer").innerHTML = '<div class="card stop"><div class="card-body">لم يجب الوكيل الآن. لا شيء ضاع.</div></div>';
    } finally { $("send").disabled = false; }
  }

  $("send").addEventListener("click", () => ask());
  $("q").addEventListener("keydown", (ev) => { if (ev.key === "Enter") ask(); });
  for (const b of document.querySelectorAll("#examples button")) {
    b.addEventListener("click", () => { $("q").value = b.dataset.q; ask(b.dataset.q); });
  }

  poll();
  setInterval(poll, 3000);
})();
