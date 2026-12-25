"""Private, opt-in export. The GitHub monitor never calls this module."""
from __future__ import annotations

import base64
import hashlib
import json
import sys
from datetime import datetime
from pathlib import Path

from personal.usage import local_usage

SOURCE = Path(__file__).resolve().parent


def write_dashboard(agenda: dict, now: datetime) -> Path:
    directory = Path("build/privado")
    directory.mkdir(parents=True, exist_ok=True)
    metrics = local_usage(Path.home(), directory / "claude.jsonl", now)
    data = {
        "readings": metrics["readings"], "tokens": metrics["tokens"], "skipped": metrics["skipped"],
        "dates": agenda["dates"], "updated": agenda["updated"], "partial": agenda["partial"],
        "generated": int(now.timestamp()),
    }
    encoded = json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    template = (SOURCE / "dashboard.html").read_text(encoding="utf-8")
    assets = ("style.css", "insights.mjs", "storage.mjs", "portability.mjs", "transfer.js", "notes.js", "dashboard.js")
    for key in assets:
        template = template.replace(f"/*{key}*/", (SOURCE / key).read_text(encoding="utf-8"))
    # O navegador inclui os espaços e as quebras de linha do módulo no cálculo.
    module = template.split('<script type="module">', 1)[1].split("</script>", 1)[0]
    digest = base64.b64encode(hashlib.sha256(module.encode("utf-8")).digest()).decode("ascii")
    template = template.replace("/*MODULE_HASH*/", digest)
    output = directory / "uso.html"
    output.write_text(template.replace("/*DATA*/", encoded), encoding="utf-8")

    # Pass this settings file to one Claude Code invocation. Never overwrite user settings.
    command = f'"{Path(sys.executable).as_posix()}" "{(SOURCE / "claude_status.py").as_posix()}"'
    settings = {"statusLine": {"type": "command", "command": command}}
    (directory / "claude-settings.json").write_text(json.dumps(settings), encoding="utf-8")
    return output
