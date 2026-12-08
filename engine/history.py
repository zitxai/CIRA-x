"""Answers about the past, read from the agent's own incident record.

A dashboard says what is true now. This says what was asked, what the readings were, what was refused,
who signed, and when, which is the question an owner actually asks after a shift.

Three shapes, in English and Arabic:

- a clock time: "what happened at 02:35"
- a span: "what did it tell me an hour ago"
- a signature: "who signed this"
"""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone

try:  # the person asking is in Cairo, and the record is written in UTC
    from zoneinfo import ZoneInfo
    LOCAL = ZoneInfo("Africa/Cairo")
except Exception:  # pragma: no cover - a host without tzdata still answers, two hours ahead of UTC
    LOCAL = timezone(timedelta(hours=2))

CLOCK = re.compile(r"\b([01]?\d|2[0-3]):([0-5]\d)\b")
SPAN = re.compile(r"(?i)\b(last|past)\s+(hour|two hours|2 hours|shift)\b|\ban hour ago\b|"
                  r"آخر ساعة|الساعة اللي فاتت|قبل ساعة|آخر وردية|في الوردية|قبل كده|قبل شوية")
SIGNED = re.compile(r"(?i)\bwho signed\b|\bsignature\b|\bwho approved\b|\bapproval record\b|"
                    r"مين وقّع|مين وقع|مين اعتمد|التوقيع|سجل الاعتماد")
PAST = re.compile(r"(?i)\bwhat happened\b|\bwhat did it tell\b|\bhistory\b|\bearlier\b|"
                  r"إيه اللي حصل|ايه اللي حصل|حصل إيه|قبل كده|التاريخ|السجل")


def matches(question: str) -> bool:
    """Is this a question about the past rather than about the plant right now?"""
    q = str(question or "")
    if SIGNED.search(q):
        return True
    if CLOCK.search(q) and PAST.search(q):
        return True
    if SPAN.search(q) and PAST.search(q):
        return True
    return False


def _parse(ts: str) -> datetime | None:
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except (ValueError, TypeError):
        return None


def _local_clock(stamp: str) -> str:
    """The record is stored in UTC; the person reading it is on site time."""
    parsed = _parse(stamp)
    if not parsed:
        return str(stamp)[11:16]
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(LOCAL).strftime("%H:%M")


def _row_line(row: dict, lang: str) -> str:
    answer = str(row.get("answer") or "").split("\n")[0][:220]
    clock = _local_clock(str(row.get("created_at") or ""))
    verdict = ("مرفوض" if row.get("abstained") else "أجاب") if lang == "ar" else \
              ("refused" if row.get("abstained") else "answered")
    signed = row.get("decided_by")
    tail = ""
    if signed:
        tail = (f"، واعتمده {signed} في {_local_clock(str(row.get('decided_at') or ''))}" if lang == "ar"
                else f", signed by {signed} at {_local_clock(str(row.get('decided_at') or ''))}")
    return f"- {clock} · {verdict} · «{row.get('question') or '—'}» · {answer}{tail}"


def answer(question: str, rows: list[dict], now: datetime | None = None, language: str = "en") -> dict:
    """One plain sentence, then the records it came from."""
    lang = "ar" if str(language).startswith("ar") else "en"
    now = now or datetime.now(timezone.utc)
    rows = sorted(rows, key=lambda r: str(r.get("created_at") or ""), reverse=True)
    picked: list[dict] = []
    scope = ""

    if SIGNED.search(question):
        picked = [r for r in rows if r.get("decided_by")]
        scope = "signed" if lang == "en" else "موقّع"
    elif CLOCK.search(question):
        hh, mm = CLOCK.search(question).groups()
        want = f"{int(hh):02d}:{mm}"
        picked = [r for r in rows if _local_clock(str(r.get("created_at") or "")) == want]
        scope = f"{int(hh):02d}:{mm}"
    else:
        span = SPAN.search(question)
        hours = 2 if (span and "two" in span.group(0).lower()) else 1
        since = now - timedelta(hours=hours)
        picked = [r for r in rows if (_parse(r.get("created_at") or "") or now) >= since]
        scope = "last hour" if lang == "en" else "آخر ساعة"

    if not picked:
        head = (f"لا يوجد في سجلي شيء عن {scope}؛ السجل يبدأ من أول سؤال يُسأل على هذا المضيف."
                if lang == "ar" else
                f"Nothing in my record for {scope}: the record starts at the first question asked on this host.")
        return {"answer": head, "history": True, "records": [], "language": lang,
                "evidence": [], "unknowns": [head], "simulation_only": True}

    first = picked[0]
    if lang == "ar":
        head = (f"سجلي فيه {len(picked)} سؤالاً عن {scope}؛ آخرها في {_local_clock(str(first.get('created_at') or ''))}."
                if len(picked) > 1 else
                f"سجلي فيه سؤال واحد عن {scope}: «{first.get('question')}» في {_local_clock(str(first.get('created_at') or ''))}.")
    else:
        head = (f"My record holds {len(picked)} questions for {scope}; the newest is at {_local_clock(str(first.get('created_at') or ''))} site time."
                if len(picked) > 1 else
                f"My record holds one question for {scope}: \"{first.get('question')}\" at {_local_clock(str(first.get('created_at') or ''))} site time.")
    lines = [head] + [_row_line(r, lang) for r in picked[:8]]
    if lang == "ar":
        lines.append("هذه أسطر من سجل الحوادث نفسه الذي يُكتب عند كل سؤال، لا ملخّصاً أُعيدت كتابته.")
    else:
        lines.append("These lines come from the incident record written at the time of each question, not from a rewritten summary.")
    return {"answer": "\n".join(lines), "history": True, "records": picked[:8], "language": lang,
            "evidence": [f"{r.get('id')} at {r.get('created_at')}" for r in picked[:8]],
            "unknowns": [], "simulation_only": True}
