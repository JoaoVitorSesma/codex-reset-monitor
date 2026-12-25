import json
from pathlib import Path

from scripts.export_sample import export_sample


def test_sample_preserves_dates_uids_and_alarms_outside_the_checkout(tmp_path):
    before = Path.cwd()
    history, agenda, calendar = export_sample(tmp_path)
    assert Path.cwd() == before
    assert all(path.parent == tmp_path / "build" for path in (history, agenda, calendar))

    html = history.read_text(encoding="utf-8")
    rows = json.loads(html.split('id="events">', 1)[1].split("</script>", 1)[0])["rows"]
    assert len(rows) == 4
    legacy = next(row for row in rows if row["status"] == "confirmed")
    assert legacy["product"] == "Codex"
    assert legacy["time"][1] == "23/12/2026 13:00 BRT"

    dates = json.loads(agenda.read_text(encoding="utf-8"))["dates"]
    assert [event["kind"] for event in dates] == ["confirmed", "likely", "banked", "promotion"]
    data = calendar.read_bytes()
    assert data.endswith(b"\r\n")
    assert b"\n" not in data.replace(b"\r\n", b"")
    assert data.count(b"BEGIN:VEVENT\r\n") == 4
    assert data.count(b"BEGIN:VALARM\r\n") == 6
    assert b"DTSTART:20270104T000000Z\r\n" in data
    assert b"TRIGGER:-PT12H\r\n" in data
    for event in dates:
        uid = f"UID:{event['id']}@reset-monitor.local\r\n".encode()
        assert data.count(uid) == 1
