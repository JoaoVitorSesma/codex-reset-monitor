import base64
import hashlib
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest
from bs4 import BeautifulSoup

import monitor
import personal
import run_monitor
import site_export

NOW = datetime(2026, 12, 25, 12, tzinfo=timezone.utc)
STATE = {
    "events": [{
        "id": "SENSITIVE", "status": "banked", "first_seen": NOW.isoformat(),
        "expires_at": "2026-12-25T14:00:00Z", "sources": [], "private": "SENSITIVE",
    }],
    "health": {"claude_status": {"last_success": NOW.isoformat(), "consecutive_failures": 1}},
    "tokens": {"private": "SENSITIVE"},
}


def test_site_cli_uses_only_public_projections_and_starts_empty(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    private = Path("build/privado")
    private.mkdir(parents=True)
    for path in (private / "uso.html", private / "claude.jsonl", Path("build/historico.html"), Path("build/agenda.json")):
        path.write_text("SENSITIVE", encoding="utf-8")

    def forbidden(*args, **kwargs):
        raise AssertionError("Unexpected private access, collection, publication or notification")

    monkeypatch.setattr(personal, "local_usage", forbidden)
    monkeypatch.setattr(Path, "home", forbidden)
    for name in ("collect", "send_discord", "save_state", "main"):
        monkeypatch.setattr(monitor, name, forbidden)
    monkeypatch.setattr(run_monitor, "load_state", lambda: STATE)
    monkeypatch.setattr(run_monitor, "utc_now", lambda: NOW)
    monkeypatch.setattr(sys, "argv", ["run_monitor.py", "--site"])
    assert run_monitor.main() == 0
    site = Path("build/site")
    assert {p.name for p in site.iterdir()} == {"index.html", "historico.html", "agenda.ics", "agenda.json", "_headers"}
    for output in site.iterdir():
        raw = output.read_bytes()
        assert b"SENSITIVE" not in raw and b"build/privado" not in raw
        assert b"claude-settings.json" not in raw and b"/*DATA*/" not in raw
    index = BeautifulSoup((site / "index.html").read_text(encoding="utf-8"), "html.parser")
    data = json.loads(index.select_one("#data").string)
    assert set(data) == {"site", "generated", "skipped", "tokens", "readings", "dates", "updated", "partial"}
    assert data["site"] and data["tokens"] == {"codex": {}, "claude": {}} and not data["readings"]
    assert data["partial"] and data["updated"] == int(NOW.timestamp())
    assert data["dates"][0]["product"] == "codex"
    assert data["dates"] == json.loads((site / "agenda.json").read_bytes())["dates"]
    assert b"BEGIN:VEVENT\r\n" in (site / "agenda.ics").read_bytes()
    assert index.select_one("#siteImport") and index.select_one("#importNotes") and index.select_one("#importUsage")
    assert {a["href"] for a in index.select("a")} == {"historico.html", "agenda.ics"}
    assert (private / "uso.html").read_text(encoding="utf-8") == "SENSITIVE"
    assert not Path("state").exists()


def test_site_protects_both_pages_and_keeps_untrusted_content_in_json(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    title = "</script><script>alert(1)</script>"
    event = {**STATE["events"][0], "status": "promotion", "sources": [{"title": title, "url": "javascript:test"}]}
    site = site_export.write_site({"events": [event]}, NOW).parent
    for page in site.glob("*.html"):
        soup = BeautifulSoup(page.read_text(encoding="utf-8"), "html.parser")
        policy = soup.select_one('meta[http-equiv="Content-Security-Policy"]')["content"]
        scripts = soup.select('script:not([type="application/json"])')
        assert len(scripts) == 1 and not scripts[0].has_attr("src")
        digest = base64.b64encode(hashlib.sha256(scripts[0].string.encode()).digest()).decode()
        assert f"script-src 'sha256-{digest}'" in policy
        assert all(f"{name} 'none'" in policy for name in ("default-src", "connect-src", "form-action", "base-uri"))
    history = BeautifulSoup((site / "historico.html").read_text(encoding="utf-8"), "html.parser")
    row = json.loads(history.select_one("#events").string)["rows"][0]
    assert row["source"] == title and row["url"] == ""
    assert "frame-ancestors 'none'" in (site / "_headers").read_text(encoding="utf-8")


def test_rebuild_refuses_stray_files_and_keeps_last_good_site_on_failure(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    page = site_export.write_site(STATE, NOW)
    original = {p.name: p.read_bytes() for p in page.parent.iterdir()}
    stray = page.parent / "unexpected.json"
    stray.write_text("PRIVATE", encoding="utf-8")
    with pytest.raises(ValueError, match="inesperados"):
        site_export.write_site({"events": []}, NOW)
    assert stray.read_text(encoding="utf-8") == "PRIVATE"
    stray.rename(tmp_path / "preserved.json")

    def fail(*args):
        raise OSError("simulated")

    with monkeypatch.context() as context:
        context.setattr(site_export, "write_calendar", fail)
        with pytest.raises(OSError):
            site_export.write_site({"events": []}, NOW)
    assert {p.name: p.read_bytes() for p in page.parent.iterdir()} == original
    site_export.write_site({"events": []}, NOW)
    assert b"BEGIN:VEVENT" not in (page.parent / "agenda.ics").read_bytes()


@pytest.mark.parametrize("fail_restore", [False, True])
def test_failed_directory_swap_keeps_the_previous_files(tmp_path, monkeypatch, fail_restore):
    monkeypatch.chdir(tmp_path)
    page = site_export.write_site(STATE, NOW)
    saved = page.read_bytes()
    rename = Path.rename

    def locked(path, dest):
        if path.name == "next" or (fail_restore and path.name == ".site-anterior"):
            raise PermissionError("simulated lock")
        return rename(path, dest)

    monkeypatch.setattr(Path, "rename", locked)
    with pytest.raises(PermissionError):
        site_export.write_site({"events": []}, NOW)
    previous = Path("build/.site-anterior/index.html") if fail_restore else page
    assert previous.read_bytes() == saved
    if fail_restore:
        with pytest.raises(ValueError, match="site-anterior"):
            site_export.write_site({"events": []}, NOW)


@pytest.mark.parametrize("other", ["--personal", "--viewer", "--calendar", "--refresh"])
def test_site_cannot_accidentally_enable_other_modes(other, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_monitor.py", "--site", other])
    with pytest.raises(SystemExit) as error:
        run_monitor.main()
    assert error.value.code == 2
    assert not Path("build").exists()


def test_site_cli_does_not_print_storage_errors_or_private_paths(tmp_path, monkeypatch, capsys):
    def unreadable():
        raise OSError("SENSITIVE")

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_monitor.py", "--site"])
    monkeypatch.setattr(run_monitor, "load_state", unreadable)
    with pytest.raises(SystemExit):
        run_monitor.main()
    message = capsys.readouterr().err
    assert "Não foi possível gerar o site" in message and "SENSITIVE" not in message
