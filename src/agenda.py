"""Public deadlines and portable iCalendar files. No account data is read here."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

from common import BRT, parse_dt, sha
from notifications import PRODUCTS

LABELS = {
    "likely": "Reset previsto · aguarde confirmação",
    "confirmed": "Reset confirmado",
    "banked": "Último prazo para resgatar",
    "promotion": "Fim da promoção",
}


def _instant(value: str | None) -> datetime | None:
    # A date without a clock or offset must never become an alarm at midnight.
    try:
        moment = datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None
    return moment.astimezone(timezone.utc) if moment.tzinfo else None


def event_date(event: dict) -> datetime | None:
    status = event.get("status")
    if status == "likely":
        return _instant(event.get("expected_at"))
    if status in {"banked", "promotion"}:
        return _instant(event.get("expires_at"))
    if status == "confirmed":
        return _instant(event.get("occurred_at")) or next((
            moment for s in event.get("sources", [])
            if s.get("source_kind") == "tracker" and (moment := _instant(s.get("created_at")))
        ), None)
    return None


def reminder_window(event: dict, now: datetime) -> tuple[str, str] | None:
    """Choose the most urgent threshold, never replay a missed earlier one."""
    deadline = event_date(event)
    if not deadline or deadline <= now or event["status"] == "confirmed":
        return None
    hours = 1 if deadline - now <= timedelta(hours=1) else 24
    if hours == 24 and (event["status"] == "likely" or deadline - now > timedelta(days=1)):
        return None
    key = f"{event['status']}|{deadline.isoformat()}|{hours}"
    if key == event.get("last_reminder"):
        return None
    return key, deadline.isoformat()


def public_dates(events: list[dict], now: datetime) -> list[dict]:
    result = []
    for event in events:
        moment = event_date(event)
        kind = event.get("status")
        if not moment or kind not in LABELS or event.get("product", "codex") not in PRODUCTS:
            continue
        if kind == "confirmed":
            if not now - timedelta(days=30) <= moment <= now:
                continue
        elif moment <= now:
            continue
        result.append({
            "id": sha(event["id"])[:24],
            "product": event.get("product", "codex"), "kind": kind,
            "at": int(moment.timestamp()),
            "updated": int((parse_dt(event.get("last_seen")) or moment).timestamp()),
        })
    return sorted(result, key=lambda d: d["at"])


def _stamp(seconds: int) -> str:
    return datetime.fromtimestamp(seconds, timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _fold(line: str) -> str:
    parts = []
    chunk = ""
    for char in line:
        if len((chunk + char).encode("utf-8")) > 75:
            parts.append(chunk)
            chunk = " "
        chunk += char
    return "\r\n".join([*parts, chunk])


def write_calendar(dates: list[dict], path: Path) -> Path:
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Reset Monitor//Agenda//PT",
             "CALSCALE:GREGORIAN", "X-WR-CALNAME:Reset Monitor"]
    for item in dates:
        kind, at = item["kind"], item["at"]
        name = f"{PRODUCTS[item['product']]} · {LABELS[kind]}"
        lines.extend([
            "BEGIN:VEVENT", f"UID:{item['id']}@reset-monitor.local",
            f"DTSTAMP:{_stamp(item['updated'])}", f"DTSTART:{_stamp(at)}",
            f"DTEND:{_stamp(at + 300)}", f"SUMMARY:{name}", "TRANSP:TRANSPARENT",
            "STATUS:TENTATIVE" if kind == "likely" else "STATUS:CONFIRMED",
        ])
        if kind != "confirmed":
            triggers = ["-PT1H"] if kind == "likely" else ["-P1D", "-PT1H"]
            # For overnight expirations both standard alarms would fall before 8am.
            if kind == "banked" and datetime.fromtimestamp(at, BRT).hour < 8:
                triggers.insert(1, "-PT12H")
            for trigger in triggers:
                lines.extend(["BEGIN:VALARM", f"TRIGGER:{trigger}", "ACTION:DISPLAY",
                              f"DESCRIPTION:{name}", "END:VALARM"])
        lines.append("END:VEVENT")
    lines.append("END:VCALENDAR")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(("\r\n".join(map(_fold, lines)) + "\r\n").encode("utf-8"))
    return path
