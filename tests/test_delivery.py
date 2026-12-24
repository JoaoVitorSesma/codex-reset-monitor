import json
import sys
from dataclasses import replace

import pytest
from bs4 import BeautifulSoup

import discord
import events
import monitor
import state_store
import run_monitor
from classification import assess_signal
from common import Signal
from notifications import STYLES, discord_event_payload, discord_health_payload, discord_test_payload


@pytest.fixture
def post(monkeypatch):
    monkeypatch.setattr(monitor, "utc_now", lambda: monitor.parse_dt("2026-09-10T10:05Z"))
    return Signal(
        "post1", "tracker_tibo", "Tibo", "Codex update",
        "We will reset usage limits for all paid users within the next hour.",
        "https://example.org/post", "2026-09-10T10:00Z",
    )


def test_delivery_deduplicates_a_round_and_uses_the_confirmation_source(post, monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "state.json")
    monitor.save_state({"initialized": True})
    confirmed = replace(post, id="post2", source_kind="tracker", source_name="Ledger",
                        created_at="2026-09-10T11:10Z", text="Usage limits have been reset for everyone.")
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"first": lambda: [post], "second": lambda: [confirmed]})
    monkeypatch.setenv("TEST_DISCORD", "false")
    sent = []
    monkeypatch.setattr(monitor, "send_discord", sent.append)
    monitor.main()
    monitor.main()
    payload, = sent
    assert "Reset confirmado" in payload["content"]
    assert "Ledger" in str(payload) and "08:10 BRT" in str(payload)
    assert "Previsão anterior" not in str(payload)
    event, = monitor.load_state()["events"]
    assert len(event["sources"]) == 2
    assert event["notified_statuses"] == ["confirmed"]


def test_claude_initializes_after_failure_then_alerts_only_on_upgrade(post, monkeypatch):
    state = {"initialized": True}
    future = replace(post, source_kind="claude_status")
    updates = [future]

    def failed():
        raise ValueError("offline")

    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"claude_status": failed})
    assert monitor.collect(state) == ([], [])
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"claude_status": lambda: updates})
    assert monitor.collect(state) == ([], [])
    assert state["events"][0]["notified_statuses"] == ["likely"]
    updates.append(replace(future, id="post2", created_at="2026-09-13T10:00Z",
                           text="We have reset usage limits for all paid users."))
    _, notifications = monitor.collect(state)
    (event, source, assessment, upgraded), = notifications
    assert upgraded and source.id == "post2"
    assert "Horário anunciado do reset" in str(discord_event_payload(event, source, assessment, upgraded))
    monitor.mark_notified(event)
    assert monitor.collect(state) == ([], [])


def test_codex_history_keeps_identity_and_isolated_from_claude(post):
    state = {}
    original, _, _ = events.merge_signal_into_event(state, post, assess_signal(post))
    del original["product"]
    other = replace(post, source_kind="claude_status")
    new, created, _ = events.merge_signal_into_event(state, other, assess_signal(other))
    assert created and original["id"] != new["id"]
    assert events.find_matching_event(state, post, assess_signal(post)) is original


def test_distinct_same_day_offers_and_reworded_article(post, monkeypatch):
    promo = replace(post, source_kind="claude_help", text="Get 2x usage this weekend.")
    data = [promo, replace(promo, id="promo2", url="https://example.org/new")]
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"claude_help": lambda: data})
    state = {"initialized": True, "health": {"claude_help": {"last_success": "2026-09-01T12:00Z"}}}
    _, notifications = monitor.collect(state)
    assert len(notifications) == 2
    for event, *_ in notifications:
        monitor.mark_notified(event)
    data[0] = replace(promo, created_at="2026-09-15T10:00Z", text="Get 2x usage on Saturday.")
    assert monitor.collect(state) == ([], [])
    assert len(state["events"]) == 2


def test_expired_offer_is_archived_without_notification(post, monkeypatch):
    promo = replace(post, source_kind="claude_help", text=(
        "From June 1, 2026 at 1pm PT through June 4, 2026 at 2pm PT, get 2x usage."
    ))
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"claude_help": lambda: [promo]})
    monkeypatch.setattr(monitor, "utc_now", lambda: monitor.parse_dt("2026-06-05T00:00Z"))
    state = {"initialized": True, "health": {"claude_help": {"last_success": "2026-06-01T12:00Z"}}}
    assert monitor.collect(state) == ([], [])
    assert state["events"][0]["expires_at"] == "2026-06-04T21:00:00+00:00"


def test_mobile_actions_and_colors_are_distinct_from_technical_alerts(post):
    payloads = []
    for status, style in STYLES.items():
        event = {"status": status, "product": "codex", "scope": "global_paid"}
        payload = discord_event_payload(event, post, replace(assess_signal(post), expected_at=None))
        assert style.label in payload["content"] and style.action in payload["content"]
        assert "Planos pagos" in payload["content"]
        assert "global_paid" not in str(payload) and post.text not in str(payload)
        assert payload["embeds"][0]["url"] == post.url
        payloads.append(payload)
    payloads.extend([
        discord_health_payload("claude_help", {"last_error": "private text"}),
        discord_health_payload("claude_help", {}, recovered=True),
        discord_test_payload(),
    ])
    assert "private text" not in str(payloads)
    assert all(p["allowed_mentions"] == {"parse": []} for p in payloads)
    assert len({p["embeds"][0]["color"] for p in payloads}) == len(payloads)


def test_refresh_viewer_never_sends_or_persists_and_escapes_sources(post, monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(sys, "argv", ["run_monitor.py", "--viewer", "--refresh"])
    monkeypatch.setenv("TEST_DISCORD", "true")
    monkeypatch.setattr(monitor, "send_discord", lambda _: pytest.fail("Discord must be disabled"))
    promo = replace(post, source_kind="claude_help", text="Get 2x usage this weekend.",
                    title="</script><script>alert(1)</script>", url="javascript:alert(1)")
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"claude_help": lambda: [promo]})
    assert run_monitor.main() == 0
    assert not state_store.STATE_PATH.exists()
    text = (tmp_path / "build/historico.html").read_text(encoding="utf-8")
    assert promo.title not in text
    data = json.loads(BeautifulSoup(text, "html.parser").find(id="events").string)
    row, = data["rows"]
    assert row["product"] == "Claude" and row["url"] == ""
    assert "evidence" not in row


def test_failed_delivery_does_not_save_or_leak_webhook(post, monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "state.json")
    monitor.save_state({"initialized": True})
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"codexreset": lambda: [post]})
    monkeypatch.setenv("TEST_DISCORD", "false")
    monkeypatch.setenv("DISCORD_WEBHOOK_URL", "https://example.org/private-hook")

    def fail(*args, **kwargs):
        raise discord.requests.ConnectionError("https://example.org/private-hook")

    monkeypatch.setattr(discord.requests, "post", fail)
    with pytest.raises(RuntimeError, match="Falha na entrega ao Discord") as exc:
        monitor.main()
    assert "private-hook" not in str(exc.value)
    assert monitor.load_state()["events"] == []
