from datetime import timedelta

import pytest

import monitor
import state_store
from agenda import public_dates, reminder_window, write_calendar
from classification import assess_benefits, extract_expected_at, redemption_deadline
from common import Signal, parse_dt

NOW = parse_dt("2026-12-24T01:00:00Z")


def test_prediction_requires_a_publication_time_or_an_explicit_dated_clock():
    assert extract_expected_at("within the next hour", "") is None
    assert extract_expected_at("within the next hour", "2026-12-24") is None
    assert extract_expected_at("on January 3 at 1pm PT", NOW.isoformat()) is None
    assert extract_expected_at("on January 3, 2027 at 1pm PT", "") == "2027-01-03T21:00:00+00:00"


def test_manual_deadline_has_its_own_clock_and_year_in_cross_year_offer():
    text = ("From December 21, 2026 at 11am PT to January 3, 2027 at 4pm PT, enjoy 2x usage. "
            "Some subscribers also get one limit reset. Use your reset by December 24 at 11:59pm PT.")
    signal = Signal("s", "claude_help", "Claude", "Winter offer", text, "https://example.org", NOW.isoformat())
    offer, manual = assess_benefits(signal)
    assert manual.expires_at == "2026-12-25T07:59:00+00:00"
    assert offer.expires_at == "2027-01-04T00:00:00+00:00"
    assert manual.expected_at is None
    assert redemption_deadline("Use your reset by January 1 at 1pm PT.", offer) == "2027-01-01T21:00:00+00:00"
    assert redemption_deadline("Use your reset by June 1 at 1pm PT.", offer) is None
    assert redemption_deadline("Your banked reset expires on January 5, 2027 at 8am UTC.", manual) == "2027-01-05T08:00:00+00:00"
    assert redemption_deadline("Your reset expires in 3 days.", offer) is None


def test_calendar_uses_actual_time_and_stable_uid_for_upgrades(tmp_path):
    event = {"id": "m1", "status": "likely", "expected_at": (NOW + timedelta(minutes=45)).isoformat(),
             "last_seen": NOW.isoformat(), "product": "claude", "private": "PRIVATE", "sources": []}
    dates = public_dates([event, {"id":"m2", "status":"banked", "expected_at":event["expected_at"]}], NOW)
    assert len(dates) == 1
    path = write_calendar(dates, tmp_path / "event.ics")
    text = path.read_bytes()
    assert b"PRIVATE" not in text and b"TRIGGER:-PT1H" in text and b"STATUS:TENTATIVE" in text
    assert b"DTSTART:20261224T014500Z\r\n" in text
    assert all(len(line) <= 75 for line in text.split(b"\r\n"))
    event["status"] = "confirmed"
    assert public_dates([event], NOW) == []
    assert reminder_window(event, NOW) is None
    event["occurred_at"] = NOW.isoformat()
    confirmed = public_dates([event], NOW)
    assert confirmed[0]["id"] == dates[0]["id"]
    text = write_calendar(confirmed, path).read_bytes()
    assert b"STATUS:CONFIRMED" in text and b"TRIGGER" not in text


def test_expiration_reminders_are_not_repeated_after_retry_or_expiry(tmp_path, monkeypatch):
    deadline = NOW + timedelta(hours=22)
    event = {"id": "e", "status": "banked", "expires_at": deadline.isoformat(), "product": "claude"}
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setenv("TEST_DISCORD", "false")
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {})
    monkeypatch.setattr(monitor, "utc_now", lambda: NOW)
    monitor.save_state({"initialized": True, "events": [event]})

    def fail(_):
        raise RuntimeError("offline")

    monkeypatch.setattr(monitor, "send_discord", fail)
    with pytest.raises(RuntimeError):
        monitor.main()
    assert "last_reminder" not in monitor.load_state()["events"][0]
    delivered = []
    monkeypatch.setattr(monitor, "send_discord", delivered.append)
    for minutes in (1300, 1290, 55, 20, 0, -10):
        monkeypatch.setattr(monitor, "utc_now", lambda: deadline - timedelta(minutes=minutes))
        monitor.main()
    assert len(delivered) == 2
    assert all("Claude" in p["content"] and "Prazo de resgate" in p["content"] for p in delivered)


def test_overnight_redemption_also_gets_a_daytime_calendar_alarm(tmp_path):
    event = {"id": "pass", "status": "banked", "expires_at": "2026-12-25T07:59:00Z"}
    path = write_calendar(public_dates([event], NOW), tmp_path / "day.ics")
    assert b"TRIGGER:-PT12H" in path.read_bytes()
    event["expires_at"] = "2026-12-25T12:00:00Z"
    write_calendar(public_dates([event], NOW), path)
    assert b"TRIGGER:-PT12H" not in path.read_bytes()


def test_no_reminder_for_stale_forecasts_or_missing_expiration():
    for value in ("2026-12-25", "2026-12-24T01:20:00", "1:30 am", None):
        event = {"status": "banked", "expires_at": value}
        assert reminder_window(event, NOW) is None
        assert public_dates([event], NOW) == []
    assert reminder_window({"status":"banked", "expected_at":(NOW + timedelta(minutes=10)).isoformat()}, NOW) is None
    for hours in (-1, 0, 2, 24):
        event = {"status": "likely", "expected_at": (NOW + timedelta(hours=hours)).isoformat()}
        assert reminder_window(event, NOW) is None


def test_silent_baseline_and_new_prediction_do_not_double_alert(monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setenv("TEST_DISCORD", "false")
    monkeypatch.setattr(monitor, "utc_now", lambda: NOW)
    signal = Signal("1", "tracker_tibo", "Tibo", "", "We will reset usage limits for everyone within the next hour.",
                    "https://example.org/1", NOW.isoformat())
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"codex": lambda: [signal]})
    delivered = []
    monkeypatch.setattr(monitor, "send_discord", delivered.append)
    monitor.main()
    assert delivered == []
    monitor.save_state({"initialized": True, "events": []})
    monitor.main()
    monitor.main()
    assert len(delivered) == 1


def test_confirmation_cancels_imminent_reminder(monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "state.json")
    monkeypatch.setenv("TEST_DISCORD", "false")
    monkeypatch.setattr(monitor, "utc_now", lambda: NOW)
    signal = Signal("1", "tracker_tibo", "Tibo", "", "We will reset usage limits for everyone within the next hour.",
                    "https://example.org/1", NOW.isoformat())
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"codex": lambda: [signal]})
    delivered = []
    monkeypatch.setattr(monitor, "send_discord", delivered.append)
    monitor.main()
    assert reminder_window(monitor.load_state()["events"][0], NOW)
    signal.text = "We have reset usage limits for everyone."
    monitor.main()
    assert len(delivered) == 1
    assert "Reset confirmado" in delivered[0]["content"]
    assert monitor.load_state()["events"][0]["status"] == "confirmed"
