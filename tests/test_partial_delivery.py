import json
from dataclasses import replace

import pytest
import requests

import discord
import monitor
import state_store
from common import Signal, parse_dt

NOW = parse_dt("2026-09-10T10:05Z")


@pytest.fixture
def offers(monkeypatch, tmp_path):
    monkeypatch.setenv("TEST_DISCORD", "false")
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "alerts.json")
    monkeypatch.setattr(monitor, "utc_now", lambda: NOW)
    monkeypatch.setattr(monitor, "iso_now", lambda: NOW.isoformat())
    monitor.save_state({
        "initialized": True,
        "health": {"claude_help": {"last_success": NOW.isoformat()}},
    })
    signals = [
        Signal(key, "claude_help", "Claude", key, "Get 2x usage this weekend.",
               f"https://example.org/{key}", NOW.isoformat())
        for key in ("first", "second")
    ]
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"claude_help": lambda: signals})
    return signals


def fail_second(monkeypatch):
    attempts = []

    def deliver(payload):
        attempts.append(payload)
        if len(attempts) == 2:
            raise RuntimeError("offline")

    monkeypatch.setattr(monitor, "send_discord", deliver)
    with pytest.raises(RuntimeError, match="offline"):
        monitor.main()
    return attempts


@pytest.mark.parametrize("repeat", [True, False])
def test_restart_only_retries_pending_announcement(offers, monkeypatch, repeat):
    attempts = fail_second(monkeypatch)
    first, second = monitor.load_state()["events"]
    assert first["notified_statuses"] == ["promotion"]
    assert second["notified_statuses"] == []
    assert "pending_source_id" not in first
    assert second["pending_source_id"] == "second"
    if not repeat:
        offers.clear()
    monitor.main()
    monitor.main()
    assert [p["embeds"][0]["url"].split("/")[-1] for p in attempts] == ["first", "second", "second"]
    assert all("pending_source_id" not in e for e in monitor.load_state()["events"])


def test_restart_drops_expired_announcement(offers, monkeypatch):
    offers[1] = replace(offers[1], text=(
        "From September 9, 2026 at 1pm PT through September 11, 2026 at 2pm PT, get 2x usage."
    ))
    attempts = fail_second(monkeypatch)
    offers.clear()
    monkeypatch.setattr(monitor, "utc_now", lambda: parse_dt("2026-09-12T00:00Z"))
    monitor.main()
    assert len(attempts) == 2
    assert "pending_source_id" not in monitor.load_state()["events"][1]


def test_announcement_also_covers_its_imminent_reminder(offers, monkeypatch):
    offers[0] = replace(offers[0], text=(
        "From September 9, 2026 at 1pm PT through September 10, 2026 at 2pm PT, get 2x usage."
    ))
    attempts = fail_second(monkeypatch)
    assert monitor.load_state()["events"][0]["last_reminder"]
    monitor.main()
    assert len(attempts) == 3


def test_pending_forecast_is_replaced_by_confirmation(offers, monkeypatch):
    offers[1] = replace(
        offers[1], source_kind="tracker_tibo",
        text="We will reset Codex usage limits for everyone within the next hour.",
    )
    attempts = fail_second(monkeypatch)
    offers[1] = replace(offers[1], text="We have reset Codex usage limits for everyone.")
    monitor.main()
    monitor.main()
    assert len(attempts) == 3
    assert "Reset confirmado" in attempts[2]["content"]
    assert "Previsão anterior" not in str(attempts[2])


def test_partial_health_delivery_retries_only_the_missing_alert(offers, monkeypatch):
    def fail():
        raise ValueError("offline")

    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"a": fail, "b": fail})
    monitor.main()
    monitor.main()
    attempts = fail_second(monkeypatch)
    health = monitor.load_state()["health"]
    assert health["a"]["degraded_alert_sent"]
    assert not health["b"]["degraded_alert_sent"]
    monitor.main()
    assert len(attempts) == 3
    assert attempts[-1]["content"] == attempts[1]["content"]
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"a": list, "b": list})
    attempts = fail_second(monkeypatch)
    monitor.main()
    assert len(attempts) == 3
    assert attempts[-1]["content"] == attempts[1]["content"]


@pytest.mark.parametrize("status,body", [
    (204, None), (200, {}), (200, {"id": ""}), (200, {"id": "0"}), (200, {"id": "²"}),
    (200, None), (307, {"id": "1"}),
])
def test_unconfirmed_delivery_does_not_advance_state(offers, monkeypatch, status, body):
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://example.org/secret")

    def post(url, **kwargs):
        assert kwargs["allow_redirects"] is False
        assert kwargs["params"] == {"wait": "true"}
        response = requests.Response()
        response.status_code = status
        response._content = json.dumps(body).encode() if body is not None else b""
        return response

    monkeypatch.setattr(discord.requests, "post", post)
    with pytest.raises(RuntimeError, match="confirmação"):
        monitor.main()
    assert monitor.load_state()["events"] == []


def test_discord_confirmation_requires_https_and_returns_message(monkeypatch):
    def post(url, **kwargs):
        assert url == "https://example.org/hook"
        response = requests.Response()
        response.status_code = 200
        response._content = b'{"id":"123"}'
        return response

    monkeypatch.setattr(discord.requests, "post", post)
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "http://example.org/hook")
    with pytest.raises(RuntimeError, match="Falha na entrega"):
        discord.send_discord({})
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://example.org/hook")
    assert discord.send_discord({}) == {"id": "123"}


def test_missing_source_does_not_block_new_events_or_replay_history(offers, monkeypatch, capsys):
    attempts = fail_second(monkeypatch)
    state = monitor.load_state()
    first, second = state["events"]
    first["notified_statuses"].clear()
    second["sources"].clear()
    monitor.save_state(state)
    offers[:] = [replace(offers[0], id="third", url="https://example.org/third")]
    monitor.main()
    assert "sem fonte correspondente" in capsys.readouterr().err
    assert len(attempts) == 3
    assert attempts[-1]["embeds"][0]["url"].endswith("/third")
