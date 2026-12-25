"""Interface compartilhada. Somente write_dashboard lê métricas pessoais."""
from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from common import script_digest
from personal.usage import local_usage

SOURCE = Path(__file__).resolve().parent


def render_dashboard(agenda: dict, now: datetime, *, metrics: dict | None = None) -> str:
    site = metrics is None
    if site:
        metrics = {"readings": [], "tokens": {"codex": {}, "claude": {}}, "skipped": 0}
    data = {
        "readings": metrics["readings"], "tokens": metrics["tokens"], "skipped": metrics["skipped"],
        "dates": agenda["dates"], "updated": agenda["updated"], "partial": agenda["partial"],
        "generated": int(now.timestamp()), "site": site,
    }
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")

    def asset(name: str) -> str:
        return (SOURCE / name).read_text(encoding="utf-8")

    template = asset("dashboard.html")
    template = template.replace("/*PUBLIC_PATH*/", "" if site else "../")
    template = template.replace("/*HELP*/", asset("site-help.html" if site else "local-help.html"))
    template = template.replace("/*SITE_IMPORT*/", asset("site-import.html") if site else "")
    template = template.replace("/*site-store.mjs*/", asset("site-store.mjs") if site else "")
    assets = ("style.css", "insights.mjs", "storage.mjs", "portability.mjs", "transfer.js", "notes.js", "dashboard.js")
    for key in assets:
        template = template.replace(f"/*{key}*/", asset(key))
    template = template.replace("/*MODULE_HASH*/", script_digest(template, '<script type="module">'))
    return template.replace("/*DATA*/", encoded)


def write_dashboard(agenda: dict, now: datetime) -> Path:
    directory = Path("build/privado")
    directory.mkdir(parents=True, exist_ok=True)
    metrics = local_usage(Path.home(), directory / "claude.jsonl", now)
    output = directory / "uso.html"
    output.write_text(render_dashboard(agenda, now, metrics=metrics), encoding="utf-8")

    # Pass this settings file to one Claude Code invocation. Never overwrite user settings.
    command = f'"{Path(sys.executable).as_posix()}" "{(SOURCE / "claude_status.py").as_posix()}"'
    settings = {"statusLine": {"type": "command", "command": command}}
    (directory / "claude-settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return output
