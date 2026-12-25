"""Export only public event data in an offline, self-contained HTML file."""
from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

from agenda import LABELS, public_dates, write_calendar
from common import display_brt, parse_dt, script_digest
from notifications import PRODUCTS, SOURCE_NAMES, STYLES, audience, event_time, explanation


def public_row(event: dict) -> dict:
    sources = event.get("sources", [])
    primary = next((s for s in reversed(sources) if s.get("status") == event["status"]), None)
    source = primary or (sources[0] if sources else {})
    url = source.get("url", "")
    if urlsplit(url).scheme != "https":
        url = ""
    date = source.get("created_at") or event.get("first_seen")
    # The changelog only gives a calendar date. Midnight UTC would shift it back a day in Brazil.
    if source.get("source_kind") == "claude_changelog" and (day := parse_dt(date)):
        day_label = day.strftime("%d/%m/%Y")
    else:
        day_label = display_brt(date).split(" ")[0] if date else "Sem data"
    show_title = event["status"] in {"limit_change", "promotion"} or source.get("source_kind") == "claude_help"
    return {
        "date": day_label,
        "product": PRODUCTS[event.get("product", "codex")],
        "status": event["status"],
        "audience": audience(event.get("scope", "unknown")),
        "summary": explanation(event),
        "time": event_time(event),
        "detected": display_brt(event.get("first_seen")),
        "source": source.get("title") if show_title and source.get("title") else source.get("source_name", "Fonte"),
        "url": url,
    }


def write_viewer(state: dict, path: Path = Path("build/historico.html")) -> Path:
    health = state.get("health", {})
    last_success = max((item.get("last_success") or "" for item in health.values()), default="")
    rows = [public_row(e) for e in state.get("events", []) if e.get("status") in STYLES]
    rows.sort(key=lambda r: r["date"].split("/")[::-1], reverse=True)
    data = {
        "rows": rows,
        "updated": display_brt(last_success) if last_success else "sem registro",
        "failures": [SOURCE_NAMES.get(k, k) for k, item in health.items() if item.get("consecutive_failures")],
        "types": {key: style.label for key, style in STYLES.items()},
    }
    encoded = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    template = Path(__file__).with_name("index.html").read_text(encoding="utf-8")
    template = template.replace("/*SCRIPT_HASH*/", script_digest(template, "<script>"))
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(template.replace("/*EVENT_DATA*/", encoded), encoding="utf-8")
    return path


def _valid_agenda(data: object) -> bool:
    """Confere o cache antes de usá-lo no painel e no calendário público."""
    def timestamp(value: object) -> bool:
        # O fim do evento fica cinco minutos depois do início em UTC.
        return type(value) is int and 0 <= value <= 253402300799 - 300

    if not isinstance(data, dict) or data.keys() != {"dates", "updated", "partial"}:
        return False
    if not timestamp(data["updated"]) or type(data["partial"]) is not bool or not isinstance(data["dates"], list):
        return False
    for item in data["dates"]:
        if not isinstance(item, dict) or item.keys() != {"id", "product", "kind", "at", "updated"}:
            return False
        if not isinstance(item["id"], str) or not re.fullmatch(r"[0-9a-f]{24}", item["id"]):
            return False
        if item["product"] not in PRODUCTS or item["kind"] not in LABELS:
            return False
        if not timestamp(item["at"]) or not timestamp(item["updated"]):
            return False
    return True


def public_agenda(state: dict, now: datetime) -> dict:
    """Gera a agenda sem ler arquivos de exportações anteriores."""
    health = state.get("health", {})
    times = [parse_dt(source.get("last_success")) for source in health.values()]
    agenda = {
        "dates": public_dates(state["events"], now),
        "updated": max((int(moment.timestamp()) for moment in times if moment), default=0),
        "partial": any(source.get("consecutive_failures") for source in health.values()),
    }
    if not _valid_agenda(agenda):
        raise ValueError("A agenda pública é inválida.")
    return agenda


def export_local(state: dict, now: datetime, reuse_latest: bool) -> tuple[Path, dict]:
    """Keep the public HTML and its dates together between offline dashboard updates."""
    public = Path("build/historico.html")
    saved = Path("build/agenda.json")
    agenda = public_agenda(state, now)
    reused = False
    if reuse_latest and saved.exists() and public.exists():
        try:
            cached = json.loads(saved.read_text(encoding="utf-8"))
            if _valid_agenda(cached) and cached["updated"] > agenda["updated"]:
                agenda = cached
                reused = True
        except (OSError, ValueError, TypeError, RecursionError):
            pass  # Regenerate a missing or interrupted export from the public state.
    if not reused:
        write_viewer(state, public)
        saved.write_text(json.dumps(agenda), encoding="utf-8")
    agenda["dates"] = [item for item in agenda["dates"] if item["at"] > now.timestamp()
                       or (item["kind"] == "confirmed" and now.timestamp() - item["at"] <= 30 * 86400)]
    write_calendar(agenda["dates"], Path("build/agenda.ics"))
    return public, agenda
