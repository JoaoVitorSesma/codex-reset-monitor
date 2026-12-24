"""Optional Claude Code status line. Only the two numeric quota windows leave stdin."""
import json
import sys
import time
from pathlib import Path


def quota(product: str, period: str, at: int, used, reset) -> dict | None:
    if type(used) not in (int, float) or not 0 <= used <= 100:
        return None
    if type(reset) not in (int, float) or not 0 < reset < 10000000000:
        reset = None
    return {"product": product, "period": period, "at": at, "used": used, "reset": reset}


def capture(data: dict, path: Path, at: int) -> str:
    windows = data.get("rate_limits") or {}
    rows = []
    for key, period in (("five_hour", "5h"), ("seven_day", "7d")):
        window = windows.get(key) or {}
        row = quota("claude", period, at, window.get("used_percentage"), window.get("resets_at"))
        if row:
            rows.append(row)
    if not rows:
        return "Claude · limites sem leitura"
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(rows) + "\n")
    return "Claude · " + " | ".join(f"{r['period']} {r['used']:g}% usado" for r in rows)


if __name__ == "__main__":
    target = Path(__file__).resolve().parents[2] / "build/privado/claude.jsonl"
    try:
        print(capture(json.load(sys.stdin), target, int(time.time())))
    except (ValueError, OSError, AttributeError):
        print("Claude · leitura indisponível")
