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

HEALTH = re.compile(r"(?i)\bhealth\b|\bhealthy\b|\bpulse\b|\bheart rate\b|\bvitals?\b|\bfever\b|"
                    r"\bsick\b|\bill\b|\bfell\b|\bfall detection\b|\btired\b|صحة|صحي|نبض|ضربات القلب|"
                    r"حرارة العامل|تعبان|مريض|مرض|سقط|وقع على الأرض")
PERSON = re.compile(r"(?i)\bworker[- ]?\d+|WORK-TAG-\d+|\bphysical\b|\bfatigue\b|\battention\b|"
                    r"\bsignal\b|\breading\b|حالة العامل|إجهاد|انتباه|قراءات|إشارات")
CONFLICT = re.compile(r"(?i)\bdisagree\w*\b|\bconflict\w*\b|\btwo readings\b|\bdiffer\w*\b|"
                      r"تعارض|اختلاف|مختلف|بيختلفوا|الرقمين")
RISK = re.compile(r"(?i)closest to a fault|\bnear(est)? (a )?fault\b|\babout to fail\b|\bat risk\b|"
                  r"\bwhich machine is (most|closest)\b|أقرب.*عطل|قريب من عطل|في خطر|الأخطر")
NEXT = re.compile(r"(?i)what should i do|\bwhat next\b|\bnext step\b|\bwhat do i do\b|\brecommend\w*\b|"
                  r"أعمل إيه|أعمل ايه|إيه الخطوة|الخطوة الجاية|توصي|توصية|أوصي")
MACHINES = re.compile(r"(?i)\bvibrat|\bdanger\b|\bhazard\b|\bmachine status\b|\brunning\b|"
                      r"\bwhich machines\b|\bout of line\b|اهتزاز|خطر|حالة المعدات|شغالة|تعمل|خارج الحد")
EFFORT = re.compile(r"(?i)جهد|إجهاد|\beffort\b")
SHIFT = re.compile(r"(?i)\bshift\b|\bmissing\b|\babsent\b|\bmoved\b|\bmovement\b|\bwho is on\b|"
                   r"وردية|غايب|غائب|ناقص|مش موجود|مشموجود|اتحرك|تحركوا|انتقال")
ZONES = re.compile(r"(?i)(\bwhere\b.{0,48}\b(workers?|people|operators?|team|staff|everyone)\b)|"
                   r"\bhow many\b|\bzone\b|\bzones\b|\bbreak room\b|\bengine room\b|"
                   r"فين العمال|أين العمال|كام واحد|كم واحد|كام عامل|كم عامل|كام شخص|منطقة|مناطق|"
                   r"غرفة المحركات|غرفة الاستراحة")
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


def _machine_ratio(state: dict, m: dict) -> tuple[float, str, float, float, str | None] | None:
    """How close a machine is to its own demonstration limit, and the device that said so."""
    th = m.get("thresholds") or {}
    for metric in ("vibration_mm_s", "temperature_c", "pressure_bar", "current_a"):
        if metric in th and m.get(metric) is not None and th[metric]:
            device = next((r["source_id"] for r in state.get("telemetry", [])
                           if r.get("entity_id") == m["id"] and metric in (r.get("measurements") or {})), None)
            return (float(m[metric]) / float(th[metric]), metric, float(m[metric]), float(th[metric]), device)
    return None


def _conflict_pairs(state: dict) -> list[dict]:
    """Every recorded disagreement, with both numbers read out of the validator's own detail."""
    pairs = []
    for issue in (state.get("quality") or {}).get("issues") or []:
        if "conflict" not in str(issue.get("type", "")):
            continue
        detail = str(issue.get("detail", ""))
        nums = [float(x) for x in re.findall(r"=([0-9]+(?:\.[0-9]+)?)", detail)]
        devices = re.findall(r"(SENSOR-[A-Z]+-\d+)", detail)
        pairs.append({"detail": detail, "values": nums, "devices": devices})
    return pairs


def _health_answer(state: dict, lang: str) -> list[str]:
    """The boundary, in one sentence, plus the signals the badge actually sends."""
    people = [p for p in state.get("workforce", []) if p.get("present")]
    if lang == "ar":
        return ["لا أقول شيئاً عن صحة العامل: البطاقة ترسل المنطقة والمسافة إلى المكبس وإشارة الاستغاثة فقط، "
                "ولا يوجد في هذا النموذج نبض ولا حرارة جسم ولا كشف سقوط.",
                f"ما أستطيع عرضه: {len(people)} بطاقة على الموقع، ولكل واحدة المنطقة ومدة البقاء فيها وإشارة الانتباه والحركة، ومنها {people[0]['device'] if people else '—'}."]
    return ["I say nothing about a person's health: the badge sends the zone, the distance to the press and the SOS flag only, "
            "and this model has no pulse, no body temperature and no fall detection.",
            f"What I can show: {len(people)} tags on site, each with its zone, time in zone, attention signal and movement, starting with {people[0]['device'] if people else '—'}."]


def _risk_answer(state: dict, lang: str) -> list[str]:
    ts = state.get("timestamp", "")
    pairs = _conflict_pairs(state)
    ranked = sorted(((r, m) for m in state.get("machines", []) if (r := _machine_ratio(state, m))), key=lambda x: -x[0][0])
    if pairs:
        p = pairs[0]
        spread = None
        if len(p["values"]) >= 2:
            hi, lo = max(p["values"][:2]), min(p["values"][:2])
            spread = round((hi - lo) / hi * 100)
        if lang == "ar":
            return [f"لا أستطيع ترتيب المعدات حسب القرب من عطل الآن: مصدران يختلفان على قراءة المكبس"
                    + (f" ({p['values'][0]} و{p['values'][1]})" if len(p["values"]) >= 2 else "")
                    + (f"، والفارق {spread}٪" if spread is not None else "")
                    + "، والقاعدة تمنع الإجابة فوق ٢٥٪ على القراءة نفسها.",
                    f"لهذا لا ترتيب ولا توصية من هذه اللقطة ({ts})."]
        return [f"I cannot rank the machines by closeness to a fault right now: two sources disagree on the press reading"
                + (f" ({p['values'][0]} and {p['values'][1]} mm/s)" if len(p["values"]) >= 2 else "")
                + (f", a {spread}% spread" if spread is not None else "")
                + ", and the rule blocks an answer above 25% on the same reading.",
                f"So there is no ranking and no recommendation from this snapshot ({ts})."]
    if not ranked:
        return ["No machine carries a demonstration limit I can compare against." if lang == "en"
                else "لا توجد معدة لها حد عرض أستطيع المقارنة به."]
    ratio, m = ranked[0]
    r, metric, value, limit, device = m["thresholds"] and m and ranked[0][0]
    r, metric, value, limit, device = ranked[0][0]
    pct = round(r * 100)
    if lang == "ar":
        lines = [f"الأقرب إلى عطل الآن: {m['id']}، عند {pct}٪ من حد العرض في {metric}."]
        lines.append(f"- {m['id']}: {value} من {limit}، من {device or 'مستشعر غير مسمّى'} عند {ts}.")
        for r2, m2 in ranked[1:]:
            lines.append(f"- {m2['id']}: {round(r2[0] * 100)}٪ من حد عرضه.")
        lines.append("المعيار: ISO 20816-1 لقياس الاهتزاز على المعدات الدوارة، وحدود هنا للعرض فقط وليست حدود سلامة معتمدة.")
        return lines
    lines = [f"Closest to a fault right now: {m['id']}, at {pct}% of its demonstration limit on {metric.replace('_', ' ')}."]
    lines.append(f"- {m['id']}: {value} against a limit of {limit}, from {device or 'an unnamed device'} at {ts}.")
    for r2, m2 in ranked[1:]:
        lines.append(f"- {m2['id']}: {round(r2[0] * 100)}% of its own demonstration limit.")
    lines.append("The standard this is read against is ISO 20816-1 for vibration on rotating machinery; the limits here are demonstration limits, not approved safety limits.")
    return lines


def _conflict_answer(state: dict, lang: str) -> list[str]:
    ts = state.get("timestamp", "")
    pairs = _conflict_pairs(state)
    readings = len(state.get("telemetry") or [])
    if not pairs:
        if lang == "ar":
            return [f"لا يوجد تعارض في هذه اللقطة: المدقّق فحص {readings} قراءة ولم يجد مصدرين يختلفان على القراءة نفسها.",
                    f"اللقطة {state.get('snapshot_id')} عند {ts}."]
        return [f"No disagreement in this snapshot: the validator checked {readings} readings and found no two sources differing on the same reading.",
                f"Snapshot {state.get('snapshot_id')} at {ts}."]
    lines = []
    for p in pairs:
        spread = None
        if len(p["values"]) >= 2:
            hi, lo = max(p["values"][:2]), min(p["values"][:2])
            spread = round((hi - lo) / hi * 100)
        if lang == "ar":
            lines.append(f"التعارض: {p['detail']}" + (f"، والفارق {spread}٪." if spread is not None else "."))
        else:
            lines.append(f"The disagreement: {p['detail']}" + (f", a {spread}% spread." if spread is not None else "."))
    if lang == "ar":
        lines.append("القاعدة: إذا اختلف مصدران على القراءة نفسها بأكثر من ٢٥٪ فلا إجابة ولا ترتيب ولا توصية، ويُعرض الرقمان كما هما.")
    else:
        lines.append("The rule: when two sources differ by more than 25% on the same reading, there is no answer, no ranking and no recommendation, and both numbers are shown as they are.")
    return lines


def _next_answer(state: dict, lang: str) -> list[str]:
    ts = state.get("timestamp", "")
    alerts = state.get("alerts", [])
    quality = state.get("quality") or {}
    if _conflict_pairs(state) or quality.get("abstain"):
        if lang == "ar":
            return ["لا أستطيع أن أوصي بخطوة من هذه اللقطة: مصدران يختلفان على قراءة المكبس، والقاعدة تمنع التوصية حتى يُحل ذلك.",
                    f"اللقطة {state.get('snapshot_id')} عند {ts}. لا شيء نُفّذ ولا شيء تغيّر."]
        return ["I cannot recommend a step from this snapshot: two sources disagree on the press reading, and the rule blocks a recommendation until that is settled.",
                f"Snapshot {state.get('snapshot_id')} at {ts}. Nothing was executed and nothing changed."]
    ranked = sorted(((r, m) for m in state.get("machines", []) if (r := _machine_ratio(state, m))), key=lambda x: -x[0][0])
    top_ratio, top = ranked[0] if ranked else (None, None)
    if alerts:
        a = alerts[0]
        if lang == "ar":
            return [f"الخطوة التالية: مراجعة صيانة لـ {a.get('entity_id')}، لأن {a.get('title')}.",
                    f"- الحدث {a.get('event_id') or '—'} من {a.get('source_id')} عند {a.get('timestamp') or ts}.",
                    "- هذه مسودة مراجعة لشخص مسمّى، وليست أمراً: لا شيء يبدأ أو يوقف معدة من هنا."]
        return [f"The next step is a maintenance review of {a.get('entity_id')}, because {a.get('title')}.",
                f"- Event {a.get('event_id') or '—'} from {a.get('source_id')} at {a.get('timestamp') or ts}.",
                "- That is a draft review for a named person, not an order: nothing here starts or stops a machine."]
    if top is None:
        return ["Nothing needs a step right now: no machine carries a demonstration limit to compare." if lang == "en"
                else "لا شيء يحتاج خطوة الآن: لا معدة لها حد عرض للمقارنة."]
    r, metric, value, limit, device = ranked[0][0]
    pct = round(r * 100)
    if lang == "ar":
        return [f"لا شيء يحتاج خطوة الآن: كل معدة داخل حد العرض. الأقرب إلى حدّه {top['id']} عند {pct}٪.",
                f"- {top['id']}: {value} من {limit} في {metric}، من {device or 'مستشعر غير مسمّى'} عند {ts}.",
                "المعيار: ISO 20816-1، وحدود العرض ليست حدود سلامة معتمدة."]
    return [f"Nothing needs a step right now: every machine is inside its demonstration limit. The nearest to its own limit is {top['id']} at {pct}%.",
            f"- {top['id']}: {value} against a limit of {limit} on {metric.replace('_', ' ')}, from {device or 'an unnamed device'} at {ts}.",
            "The standard is ISO 20816-1; these demonstration limits are not approved safety limits."]


def _effort_answer(state: dict, lang: str) -> list[str]:
    """What the tags say about effort right now, and nothing beyond what a tag can say."""
    people = [p for p in state.get("workforce", []) if p.get("present")]
    if not people:
        return (["لا إشارة جهد الآن: لا أحد على الموقع."] if lang == "ar"
                else ["No effort signal now: nobody is on site."])
    lines = (["إشارات الجهد من بطاقات العاملين الآن:"] if lang == "ar"
             else ["Effort signals from the tags right now:"])
    for p in people:
        ts = _device_ts(state, p["device"]) or state.get("timestamp")
        att, fat = p.get("attention_pct"), p.get("fatigue_signal_pct")
        att_s = f"{float(att):.1f}%" if att is not None else ("لا قراءة" if lang == "ar" else "no reading")
        fat_s = f"{float(fat):.1f}%" if fat is not None else ("لا قراءة" if lang == "ar" else "no reading")
        if lang == "ar":
            lines.append(f"- {p['name']} ({p['id']}، {p['device']}): انتباه {att_s}، إجهاد {fat_s}، عند {ts}.")
        else:
            lines.append(f"- {p['name']} ({p['id']}, {p['device']}): attention {att_s}, effort signal {fat_s}, at {ts}.")
    lines.append("هذه إشارة من الجهاز، وليست استنتاجاً صحياً عن الشخص ولا حكماً على صحته." if lang == "ar"
                 else "These are signals from the device, not a health conclusion about the person.")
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
    """Which group this question belongs to, or None."""
    q = str(question or "")
    if HEALTH.search(q):
        return "health"
    if PERSON.search(q):
        return "person"
    if CONFLICT.search(q):
        return "conflict"
    if RISK.search(q):
        return "risk"
    if NEXT.search(q):
        return "next"
    if MACHINES.search(q):
        return "machines"
    if EFFORT.search(q):
        return "effort"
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
            "shift": _shift_answer, "risk": _risk_answer, "conflict": _conflict_answer,
            "next": _next_answer, "health": _health_answer, "effort": _effort_answer}.get(intent)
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
    # the same facts the answer counted, in the record's own shape: which tag, which zone, which
    # moment. The record is what a supervisor reads afterwards, so it carries the readings, not a
    # summary of them.
    citations = [{"entity": p["id"], "field": "zone", "value": p["zone"], "source": p["device"],
                  "at": _device_ts(state, p["device"]) or state.get("timestamp")}
                 for p in people if p.get("present") and p["id"] in cited]
    return {
        "answer": "\n".join(lines),
        "intent": intent,
        "language": lang,
        "entities": cited,
        "evidence": [f"{p['device']} -> {p['id']} {p['zone']} at {_device_ts(state, p['device']) or state.get('timestamp')}"
                     for p in people if p.get("present") and p["id"] in cited],
        "unknowns": gaps,
        "citations": citations,
        "mode": "LOCAL TOOL-DRIVEN DEMO AGENT",
        "guardrail": ("لا شيء هنا يشغّل أو يوقف معدة. كل ما يُقترح مسودة حتى يوافق عليه شخص مسمّى."
                      if lang == "ar" else
                      "Nothing here starts or stops a machine. Anything proposed is a draft until a named person approves it."),
        "simulation_only": True,
    }
