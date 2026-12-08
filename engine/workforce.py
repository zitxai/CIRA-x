"""The people layer's answering organ: a supervisor's questions, answered from the roster and the tags.

Every number in these answers comes from a gated tool result, and every number carries the device it
came from and the time it was read. The reading is a signal from a device; nothing here concludes
anything about a person's health.

Five question groups, in English and Arabic:

- where the workers are, and how many are in each zone
- what they are doing right now
- machine status, the vibration readings, and where the danger is
- who is on shift, who is missing, and where people have moved
- the state of one person, as device signals

A question outside those groups returns None, and the caller keeps its own path.
"""
from __future__ import annotations

import re
from datetime import datetime

ZONE_ORDER = ("ENGINE-ROOM", "LINE-A", "PACKING", "BREAK-ROOM", "CONTROL-ROOM")
STALE_S = 300

PERSON = re.compile(r"(?i)\bworker[- ]?\d+|WORK-TAG-\d+|\bphysical\b|\bfatigue\b|\battention\b|"
                    r"\bsignal\b|\breading\b|حالة العامل|إجهاد|انتباه|قراءات|إشارات")
MACHINES = re.compile(r"(?i)\bvibrat|\bdanger\b|\bhazard\b|\bmachine status\b|\brunning\b|"
                      r"\bwhich machines\b|اهتزاز|خطر|حالة المعدات|شغالة|تعمل")
SHIFT = re.compile(r"(?i)\bshift\b|\bmissing\b|\babsent\b|\bmoved\b|\bmovement\b|\bwho is on\b|"
                   r"وردية|غايب|غائب|ناقص|اتحرك|تحركوا|انتقال")
ZONES = re.compile(r"(?i)(\bwhere\b.{0,48}\b(workers?|people|operators?|team|staff|everyone)\b)|"
                   r"\bhow many\b|\bzone\b|\bzones\b|\bbreak room\b|\bengine room\b|"
                   r"فين العمال|أين العمال|كام واحد|كم واحد|منطقة|مناطق|غرفة المحركات|غرفة الاستراحة")
ACTIVITY = re.compile(r"(?i)\bdoing\b|\bwhat are they\b|\bwhat is everyone\b|\bactivity\b|"
                      r"بيعملوا|يعملون|بيشتغلوا|نشاط")


def _parse(ts: str):
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def _age_s(ts: str, now: str) -> float | None:
    a, b = _parse(ts), _parse(now)
    if not a or not b:
        return None
    return (b - a).total_seconds()


def _zone(state: dict, zone_id: str) -> dict:
    return next((z for z in state.get("zones", []) if z["id"] == zone_id), {"id": zone_id, "ar": zone_id, "en": zone_id})


def _device_ts(state: dict, device: str) -> str | None:
    row = next((r for r in state.get("telemetry", []) if r.get("source_id") == device), None)
    return (row or {}).get("timestamp")


def _names(people: list[dict], ids: list[str], lang: str) -> str:
    sep = "، " if lang == "ar" else ", "
    out = []
    for pid in ids:
        p = next((x for x in people if x["id"] == pid), None)
        out.append(f"{pid} ({p['name']}, {p['device']})" if p else pid)
    return sep.join(out) or ("لا أحد" if lang == "ar" else "nobody")


def _missing_readings(state: dict, people: list[dict], lang: str) -> list[str]:
    """A person whose tag has no row in this snapshot is said to be missing a reading, not calm."""
    now = state.get("timestamp", "")
    lines = []
    for p in people:
        if not p.get("present"):
            continue
        ts = _device_ts(state, p["device"])
        if not ts:
            lines.append(f"{p['device']} ({p['id']}) " + ("بلا قراءة في هذه اللقطة" if lang == "ar" else "has no reading in this snapshot"))
            continue
        age = _age_s(ts, now)
        if age is not None and age > STALE_S:
            lines.append(f"{p['device']} ({p['id']}) " + (f"آخر قراءة قبل {int(age)} ثانية" if lang == "ar" else f"last read {int(age)} s ago"))
    return lines


def _quality_line(state: dict, lang: str) -> str | None:
    issues = (state.get("quality") or {}).get("issues") or []
    if not issues:
        return None
    kinds = ", ".join(sorted({str(i.get("type")) for i in issues}))
    if lang == "ar":
        return f"المدقّق يسجّل {kinds}: حيث تختلف مصدران على القراءة نفسها يُذكر الرقمان ولا يُختار أحدهما."
    return f"The validator records {kinds}: where two sources disagree on the same reading both numbers are named and neither is chosen."


def _zones_answer(state: dict, lang: str) -> list[str]:
    people = state.get("workforce", [])
    roster = state.get("roster", {})
    ts = state.get("timestamp", "")
    if lang == "ar":
        lines = [f"على الموقع الآن {roster.get('on_site', 0)} من {len(people)}، و{roster.get('off_site', 0)} خارج الموقع."]
        for zone_id in ZONE_ORDER:
            z = _zone(state, zone_id)
            here = [p["id"] for p in people if p.get("zone") == zone_id]
            lines.append(f"{z.get('ar', zone_id)} ({zone_id}): {len(here)}" + (f" — {_names(people, here, lang)}" if here else ""))
        lines.append(f"كل عدد مقروء من بطاقة الشخص في اللقطة {state.get('snapshot_id')} عند {ts}.")
        return lines
    lines = [f"On site now: {roster.get('on_site', 0)} of {len(people)}; {roster.get('off_site', 0)} off site."]
    for zone_id in ZONE_ORDER:
        z = _zone(state, zone_id)
        here = [p["id"] for p in people if p.get("zone") == zone_id]
        lines.append(f"{z.get('en', zone_id)} ({zone_id}): {len(here)}" + (f" — {_names(people, here, lang)}" if here else ""))
    lines.append(f"Every count is read from the person's own tag in snapshot {state.get('snapshot_id')} at {ts}.")
    return lines


def _activity_answer(state: dict, lang: str) -> list[str]:
    people = [p for p in state.get("workforce", []) if p.get("present")]
    ts = state.get("timestamp", "")
    lines = []
    if lang == "ar":
        lines.append(f"ما يفعله من هم على الموقع الآن، من بطاقاتهم عند {ts}:")
        for p in people:
            z = _zone(state, p["zone"])
            lines.append(f"- {p['id']} ({p['name']}): {p.get('activity_ar') or p.get('activity')}، في {z.get('ar', p['zone'])} منذ {int(p['time_in_zone_s'])} ثانية، من {p['device']}")
        return lines
    lines.append(f"What the people on site are doing, from their tags at {ts}:")
    for p in people:
        z = _zone(state, p["zone"])
        lines.append(f"- {p['id']} ({p['name']}): {p.get('activity')}, in {z.get('en', p['zone'])} for {int(p['time_in_zone_s'])} s, from {p['device']}")
    return lines


STATUS_AR = {"running": "يعمل", "stopped": "متوقف", "idle": "بلا حمل", "fault": "عطل"}


def _machines_answer(state: dict, lang: str) -> list[str]:
    ts = state.get("timestamp", "")
    machines = state.get("machines", [])
    alerts = state.get("alerts", [])
    people = [p for p in state.get("workforce", []) if p.get("present")]
    lines = []
    if lang == "ar":
        lines.append(f"حالة المعدات عند {ts}، من مستشعراتها:")
        for m in machines:
            bits = [f"{m['id']}: {STATUS_AR.get(str(m.get('status')), m.get('status'))}"]
            if "vibration_mm_s" in m:
                bits.append(f"اهتزاز {m['vibration_mm_s']} مم/ث")
            if "temperature_c" in m:
                bits.append(f"حرارة {m['temperature_c']}°م")
            if "pressure_bar" in m:
                bits.append(f"ضغط {m['pressure_bar']} بار")
            th = m.get("thresholds") or {}
            if "vibration_mm_s" in th:
                bits.append(f"حد العرض {th['vibration_mm_s']} مم/ث")
            lines.append("- " + "، ".join(bits))
        if alerts:
            lines.append("أين الخطر:")
            for a in alerts:
                lines.append(f"- {a.get('title')} — {a.get('entity_id')}، من {a.get('source_id')} عند {a.get('timestamp') or ts}")
        else:
            lines.append("لا حدث فوق حد العرض في هذه النافذة.")
        press = next((m for m in machines if m["id"] == "PRESS-01"), None)
        near = sorted((p for p in people if p.get("zone") == "LINE-A"), key=lambda p: p["time_in_zone_s"])[:1]
        if press and near:
            lines.append(f"أقرب شخص مسجّل إلى خلية المكبس: {near[0]['id']} في {near[0]['zone']}، من {near[0]['device']} عند {_device_ts(state, near[0]['device']) or ts}.")
        return lines
    lines.append(f"Machine status at {ts}, from each machine's own sensor:")
    for m in machines:
        bits = [f"{m['id']}: {m.get('status')}"]
        if "vibration_mm_s" in m:
            bits.append(f"vibration {m['vibration_mm_s']} mm/s")
        if "temperature_c" in m:
            bits.append(f"temperature {m['temperature_c']} C")
        if "pressure_bar" in m:
            bits.append(f"pressure {m['pressure_bar']} bar")
        th = m.get("thresholds") or {}
        if "vibration_mm_s" in th:
            bits.append(f"demonstration limit {th['vibration_mm_s']} mm/s")
        lines.append("- " + ", ".join(bits))
    if alerts:
        lines.append("Where the danger is:")
        for a in alerts:
            lines.append(f"- {a.get('title')} — {a.get('entity_id')}, from {a.get('source_id')} at {a.get('timestamp') or ts}")
    else:
        lines.append("No event is above its demonstration limit in this window.")
    press = next((m for m in machines if m["id"] == "PRESS-01"), None)
    near = sorted((p for p in people if p.get("zone") == "LINE-A"), key=lambda p: p["time_in_zone_s"])[:1]
    if press and near:
        lines.append(f"The nearest recorded person to the press cell is {near[0]['id']} in {near[0]['zone']}, from {near[0]['device']} at {_device_ts(state, near[0]['device']) or ts}.")
    return lines


def _shift_answer(state: dict, lang: str) -> list[str]:
    people = state.get("workforce", [])
    roster = state.get("roster", {})
    ts = state.get("timestamp", "")
    moved = sorted((p for p in people if p.get("present")), key=lambda p: p["time_in_zone_s"])[:3]
    if lang == "ar":
        lines = [f"الوردية A على الموقع: {len(roster.get('shift_a', []))}، الوردية B على الموقع: "
                 f"{sum(1 for p in people if p.get('shift') == 'B' and p.get('present'))}."]
        lines.append("غائب عن الموقع: " + _names(people, roster.get("missing", []), lang) + ".")
        lines.append(f"آخر من انتقل بين المناطق، من بطاقته عند {ts}:")
        for p in moved:
            z = _zone(state, p["zone"])
            lines.append(f"- {p['id']} ({p['name']}) في {z.get('ar', p['zone'])} منذ {int(p['time_in_zone_s'])} ثانية، من {p['device']}")
        return lines
    lines = [f"Shift A on site: {len(roster.get('shift_a', []))}; shift B on site: "
             f"{sum(1 for p in people if p.get('shift') == 'B' and p.get('present'))}."]
    lines.append("Missing from the site: " + _names(people, roster.get("missing", []), lang) + ".")
    lines.append(f"Who moved most recently, from their own tag at {ts}:")
    for p in moved:
        z = _zone(state, p["zone"])
        lines.append(f"- {p['id']} ({p['name']}) in {z.get('en', p['zone'])} for {int(p['time_in_zone_s'])} s, from {p['device']}")
    return lines


def _person_answer(state: dict, lang: str, question: str) -> list[str]:
    people = state.get("workforce", [])
    asked = re.findall(r"(?i)WORKER[- ]?(\d+)|WORK-TAG-(\d+)", question)
    ids = [f"WORKER-{(a or b).zfill(2)}" for a, b in asked]
    picked = [p for p in people if p["id"] in ids] or [p for p in people if p.get("present")][:1]
    lines = []
    for p in picked:
        ts = _device_ts(state, p["device"]) or state.get("timestamp")
        z = _zone(state, p["zone"] or "")
        if lang == "ar":
            if not p.get("present"):
                lines.append(f"{p['id']} ({p['name']}) خارج الموقع: بطاقته {p['device']} لا ترسل قراءة، وغياب القراءة ليس دليل هدوء.")
                continue
            lines.append(f"{p['id']} ({p['name']})، {p.get('role_ar') or p.get('role')}، وردية {p['shift']}، في {z.get('ar', p['zone'])} منذ {int(p['time_in_zone_s'])} ثانية.")
            lines.append(f"إشارات من {p['device']} عند {ts}: الحضور داخل المنطقة، الحركة {p['movement_m']} م، الانتباه {p['attention_pct']}٪، إشارة الإجهاد {p['fatigue_signal_pct']}٪، {p.get('activity_ar') or p.get('activity')}.")
        else:
            if not p.get("present"):
                lines.append(f"{p['id']} ({p['name']}) is off site: their tag {p['device']} sends no reading, and an absent reading is not evidence of calm.")
                continue
            lines.append(f"{p['id']} ({p['name']}), {p.get('role')}, shift {p['shift']}, in {z.get('en', p['zone'])} for {int(p['time_in_zone_s'])} s.")
            lines.append(f"Signals from {p['device']} at {ts}: presence in zone, movement {p['movement_m']} m, attention {p['attention_pct']}%, fatigue signal {p['fatigue_signal_pct']}%, {p.get('activity')}.")
    return lines


def _closing(state: dict, lang: str, device_ts: str | None) -> list[str]:
    lines = []
    if lang == "ar":
        lines.append(f"إشارات من جهاز عند {device_ts or state.get('timestamp')}، ولا يُستنتج منها أي حكم طبي. كل الأرقام اصطناعية.")
    else:
        lines.append(f"Signals from a device at {device_ts or state.get('timestamp')}; no medical conclusion is drawn from them. Every number is synthetic.")
    quality = _quality_line(state, lang)
    if quality:
        lines.append(quality)
    return lines


def detect(question: str) -> str | None:
    """Which of the five groups this question belongs to, or None."""
    q = str(question or "")
    if PERSON.search(q):
        return "person"
    if MACHINES.search(q):
        return "machines"
    if SHIFT.search(q):
        return "shift"
    if ZONES.search(q):
        return "zones"
    if ACTIVITY.search(q):
        return "activity"
    return None


def answer(question: str, state: dict, language: str = "en") -> dict | None:
    """The people layer's answer to one question, or None when the question is not about people."""
    intent = detect(question)
    if intent is None:
        return None
    if not str(language).startswith(("ar", "en")):
        return None
    lang = "ar" if str(language).startswith("ar") else "en"
    body = {"zones": _zones_answer, "activity": _activity_answer, "machines": _machines_answer,
            "shift": _shift_answer}.get(intent)
    lines = body(state, lang) if body else _person_answer(state, lang, question)
    people = state.get("workforce", [])
    devices = sorted({p["device"] for p in people if p.get("present")})
    first_ts = _device_ts(state, devices[0]) if devices else state.get("timestamp")
    lines += _closing(state, lang, first_ts)
    gaps = _missing_readings(state, people, lang)
    if gaps:
        lines.append("فجوات في القراءة:" if lang == "ar" else "Gaps in the reading:")
        lines += ["- " + g for g in gaps]
    cited = [p["id"] for p in people if p.get("present") and p["id"] in str(lines)]
    return {
        "answer": "\n".join(lines),
        "intent": intent,
        "language": lang,
        "entities": cited,
        "evidence": [f"{p['device']} -> {p['id']} {p['zone']} at {_device_ts(state, p['device']) or state.get('timestamp')}"
                     for p in people if p.get("present") and p["id"] in cited],
        "unknowns": gaps,
        "mode": "LOCAL TOOL-DRIVEN DEMO AGENT",
        "guardrail": ("لا شيء هنا يشغّل أو يوقف معدة. كل ما يُقترح مسودة حتى يوافق عليه شخص مسمّى."
                      if lang == "ar" else
                      "Nothing here starts or stops a machine. Anything proposed is a draft until a named person approves it."),
        "simulation_only": True,
    }
