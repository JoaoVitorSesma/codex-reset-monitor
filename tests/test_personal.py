import base64
import hashlib
import json
import os
import sys
from datetime import timedelta
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

import monitor
import personal
import run_monitor
import state_store
from common import parse_dt
from personal.claude_status import capture
from personal.usage import local_usage
from viewer import export_local

NOW = parse_dt("2026-12-24T01:00:00Z")
STAMP = int(NOW.timestamp())


def session(path, *rows):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows) + '{"usage":', encoding="utf-8")
    os.utime(path, (STAMP, STAMP))


def codex(timestamp, used=30, limit_id="codex"):
    return {
        "type": "event_msg", "timestamp": timestamp, "private": "SENSITIVE",
        "payload": {
            "type": "token_count",
            "rate_limits": {
                "limit_id": limit_id,
                "primary": {"window_minutes": 300, "used_percent": used, "resets_at": STAMP + 600},
                "secondary": {"window_minutes": 10080, "used_percent": 0},
            },
            "info": {
                "total_token_usage": {"total_tokens": 999},
                "last_token_usage": {"input_tokens": 65, "cached_input_tokens": 50,
                                     "output_tokens": 20, "reasoning_output_tokens": 10},
            },
        },
    }


def test_codex_splits_cache_and_updates_limits_even_if_totals_repeat(tmp_path):
    day = "2026-12-24T00:"
    missing = codex(day + "12:00Z", 32)
    missing["payload"]["info"] = None
    session(tmp_path / ".codex/sessions/x.jsonl",
            codex("2026-10-01T00:00:00Z"), codex(day + "10:00Z"), missing,
            codex(day + "14:00Z", 37), codex(day + "15:00Z", 99, "other"),
            codex(day + "16:00Z", 105), codex("2026-12-25T00:00:00Z"))
    data = local_usage(tmp_path, tmp_path / "none", NOW)
    assert data["tokens"]["codex"] == {"2026-12-23": [15, 50, 20]}
    assert [r["used"] for r in data["readings"] if r["period"] == "5h"] == [30, 32, 37]
    assert all(r["used"] == 0 for r in data["readings"] if r["period"] == "7d")
    assert data["readings"][0]["reset"] == STAMP + 600
    assert "SENSITIVE" not in json.dumps(data)


def test_claude_counts_one_response_for_repeated_streaming_blocks_and_copies(tmp_path):
    def assistant(amount):
        return {"type": "assistant", "timestamp": NOW.isoformat(), "message": {
            "id": "SENSITIVE-ID", "content": "SENSITIVE", "usage": {
                "input_tokens": 10, "cache_creation_input_tokens": 20,
                "cache_read_input_tokens": 30, "output_tokens": amount,
            },
        }}

    folder = tmp_path / ".claude/projects"
    session(folder / "one.jsonl", assistant(2), assistant(12), assistant(4))
    session(folder / "two.jsonl", assistant(12), {**assistant(100), "type": "user"})
    data = local_usage(tmp_path, tmp_path / "none", NOW)
    assert data["tokens"]["claude"] == {"2026-12-23": [30, 30, 12]}
    assert data["readings"] == []
    assert "SENSITIVE" not in json.dumps(data)


def test_status_line_ignores_context_window_cost_and_unrelated_fields(tmp_path):
    snapshots = tmp_path / "claude.jsonl"
    event = {"context_window": {"used_percentage": 100}, "transcript_path": "SENSITIVE",
             "cost": {"total_cost_usd": 98}}
    assert "sem leitura" in capture(event, snapshots, STAMP)
    assert not snapshots.exists()
    event["rate_limits"] = {"five_hour": {"used_percentage": 0, "resets_at": STAMP+80},
                            "seven_day": {"used_percentage": 55.5}}
    assert "55.5%" in capture(event, snapshots, STAMP)
    assert "SENSITIVE" not in snapshots.read_text()
    assert local_usage(tmp_path, snapshots, NOW)["readings"] == [
        {"product": "claude", "period": "5h", "at": STAMP, "reset": STAMP+80, "used": 0},
        {"product": "claude", "period": "7d", "at": STAMP, "reset": None, "used": 55.5},
    ]


def test_private_mode_is_opt_in_and_never_publishes_metrics(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(run_monitor, "utc_now", lambda: NOW)
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "state" / "alerts.json")
    session(tmp_path / ".codex/sessions/private.jsonl", codex(NOW.isoformat(), 37.1234))

    def forbidden(*args):
        raise AssertionError("Unexpected data access, state write or notification")

    for name in ("collect", "save_state", "send_discord"):
        monkeypatch.setattr(monitor, name, forbidden)
    monkeypatch.setattr(sys, "argv", ["run_monitor.py", "--personal"])
    assert run_monitor.main() == 0
    page = Path("build/privado/uso.html").read_text(encoding="utf-8")
    data = json.loads(BeautifulSoup(page, "html.parser").select_one("#data").string)
    assert data["readings"][0]["used"] == 37.1234
    assert "SENSITIVE" not in page
    soup = BeautifulSoup(page, "html.parser")
    assert soup.select_one("#usagePreview").has_attr("hidden")
    assert all(not field.has_attr("checked") for field in soup.select("#usagePreview input"))
    assert soup.select_one("#preview").has_attr("hidden")
    choices = soup.select('#conflict input[type="radio"][name="noteVersion"]')
    assert {choice["value"] for choice in choices} == {"local", "incoming"}
    assert not any(choice.has_attr("checked") for choice in choices)
    policy = soup.find("meta", attrs={"http-equiv": "Content-Security-Policy"})["content"]
    script = soup.select_one('script[type="module"]').string.encode("utf-8")
    assert b"function setupTransfers(" in script and b"function previewUsage(" in script
    assert b"function setupNotes(" in script and b"function applyJournalImport(" in script
    digest = base64.b64encode(hashlib.sha256(script).digest()).decode("ascii")
    assert f"script-src 'sha256-{digest}'" in policy
    for directive in ("default-src", "connect-src", "form-action", "base-uri"):
        assert f"{directive} 'none'" in policy
    assert not state_store.STATE_PATH.exists()
    assert not Path("state/agenda.ics").exists()

    monkeypatch.setattr(Path, "home", forbidden)
    for mode in ("--viewer", "--calendar"):
        monkeypatch.setattr(sys, "argv", ["run_monitor.py", mode])
        assert run_monitor.main() == 0
    for path in ("build/historico.html", "build/agenda.json", "build/agenda.ics", "state/agenda.ics"):
        public = Path(path).read_text(encoding="utf-8")
        assert "37.1234" not in public
        assert "reset-monitor:usage" not in public
    assert not state_store.STATE_PATH.exists()


def test_public_agenda_cannot_replace_local_metrics(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    agenda = {"dates": [], "updated": STAMP, "partial": False, "readings": ["NOT_PUBLIC"], "tokens": {}}
    page = personal.write_dashboard(agenda, NOW).read_text(encoding="utf-8")
    data = json.loads(BeautifulSoup(page, "html.parser").select_one("#data").string)
    assert data["readings"] == []
    assert data["tokens"] == {"codex": {}, "claude": {}}
    assert "NOT_PUBLIC" not in page


@pytest.mark.parametrize("change", [
    {"id": "NOT_PUBLIC"}, {"extra": "NOT_PUBLIC"}, {"kind": "other"}, {"product": "other"},
    {"at": 10**30}, {"updated": False}, {"at": "invalid"},
])
def test_invalid_cached_date_is_rebuilt_before_calendar_or_dashboard(tmp_path, monkeypatch, change):
    monkeypatch.chdir(tmp_path)
    current = {"events": []}
    export_local(current, NOW, reuse_latest=False)
    date = {"id": "a" * 24, "product": "codex", "kind": "banked", "at": STAMP + 60, "updated": STAMP}
    cache = {"dates": [{**date, **change}], "partial": False, "updated": STAMP}
    path = Path("build/agenda.json")
    path.write_text(json.dumps(cache), encoding="utf-8")
    _, fresh = export_local(current, NOW, reuse_latest=True)
    assert fresh == {"dates": [], "partial": False, "updated": 0}
    assert json.loads(path.read_text(encoding="utf-8")) == fresh
    assert b"BEGIN:VEVENT" not in Path("build/agenda.ics").read_bytes()


def test_offline_export_uses_recent_public_dates_and_drops_expired_alerts(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    current = {
        "events": [{"id": "test", "status": "banked", "product": "claude",
                    "expires_at": (NOW + timedelta(hours=1)).isoformat()}],
        "health": {"claude_help": {"last_success": NOW.isoformat()}},
    }
    page, fresh = export_local(current, NOW, reuse_latest=False)
    older = {"events": []}
    _, offline = export_local(older, NOW + timedelta(minutes=2), reuse_latest=True)
    assert offline == fresh
    assert "Claude" in page.read_text(encoding="utf-8")
    _, expired = export_local(older, NOW + timedelta(hours=1), reuse_latest=True)
    assert expired["dates"] == []
    assert b"VEVENT" not in Path("build/agenda.ics").read_bytes()
