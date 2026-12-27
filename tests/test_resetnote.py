from dataclasses import replace
from xml.sax.saxutils import escape

import pytest
import requests

import events
import monitor
import state_store
from agenda import event_date, public_dates, reminder_window
from classification import assess_signal
from common import parse_dt
from notifications import SOURCE_NAMES, discord_event_payload, event_time
from sources import codex
from sources.http import PUBLIC_HOSTS, get_public

NOW = parse_dt("2026-12-20T12:00:00Z")
BASE = "https://codexreset.postharness.com/en/"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(codex, "utc_now", lambda: NOW)
    monkeypatch.setattr(monitor, "utc_now", lambda: NOW)
    monkeypatch.setattr(monitor, "iso_now", lambda: NOW.isoformat())
    monkeypatch.setattr(events, "iso_now", lambda: NOW.isoformat())


def feed(*items):
    return (
        '<rss version="2.0"><channel><title>ResetNote: Codex reset history</title>'
        f'<link>{BASE}</link>{"".join(items)}</channel></rss>'
    ).encode()


def item(title="Reset complete", description="Confirmed by the official completion post.",
         guid="123", posted="Sat, 19 Dec 2026 23:00:00 +0100", link=None):
    return (
        f"<item><title>{escape(title)}</title><guid>{escape(guid)}</guid>"
        f"<link>{escape(link or BASE + '#r-' + guid)}</link><pubDate>{posted}</pubDate>"
        f"<description>{escape(description)}</description></item>"
    )


def test_fetch_resetnote_uses_one_fixed_https_origin_and_dated_links(monkeypatch):
    def get(url, **kwargs):
        assert url == BASE + "rss.xml"
        assert kwargs["allow_redirects"] is False
        result = requests.Response()
        result.status_code = 200
        result._content = feed(item())
        return result

    monkeypatch.setattr(requests, "get", get)
    signal, = codex.fetch_resetnote()
    assert signal.product == "codex"
    assert signal.source_kind == "resetnote"
    assert signal.id == "resetnote-123"
    assert signal.url == BASE + "#r-123"
    assert signal.created_at == "2026-12-19T22:00:00+00:00"


@pytest.mark.parametrize("title,description,expected", [
    ("Reset complete", "Confirmed by the official completion post.", "confirmed"),
    ("Day 20 · Reset applied", "Confirmed by a follow-up post saying it had fully rolled out.", "confirmed"),
    ("Reset complete", "Tibo confirmed the previous global reset was complete.", "confirmed"),
    ("Banked reset granted", "Official confirmation that the banked reset has been granted.", "banked"),
    ("Banked reset", "An announcement about a banked reset for later use.", "banked"),
    ("Reset announced", "A follow-up reply says it applies the next day. Not counted as a completion.", "likely"),
    ("Reset complete", "User reports across sources confirm the reset is complete.", None),
    ("Reset complete", "No confirmation from the original author.", None),
    ("Reset complete", "Has the reset been confirmed by the official completion post?", None),
    ("Reset complete", "Confirmed by the official completion post?", None),
    ("Banked reset", "How to redeem your existing banked reset.", None),
    ("Reset forecast", "We will reset limits for everyone next week.", None),
    ("Reset mostly rolled out", "Users reported that the reset had mostly propagated.", None),
    ("Reset announced", "Checking whether there will be a reset.", None),
    ("Weekly limits reset for some accounts", "Users reported a return to 100%.", None),
])
def test_resetnote_requires_explicit_evidence(title, description, expected):
    signal, = codex.parse_resetnote(feed(item(title, description)))
    result = assess_signal(signal)
    assert result.status == expected
    assert result.expected_at is None
    assert result.expires_at is None
    if expected:
        assert result.type == ("banked_reset" if expected == "banked" else "automatic_reset")
        assert result.confidence < 90


def test_partial_rollout_and_second_announcement_alert_once_then_upgrade(monkeypatch):
    state = {"initialized": True, "health": {"resetnote": {"last_success": NOW.isoformat()}}}
    current = codex.parse_resetnote(feed(
        item("Reset announced", "Checking application reports after the announcement.", guid="456"),
        item("Reset mostly rolled out", "Tibo reported that the reset had mostly propagated. "
             "No global completion time was confirmed.", posted="Sat, 19 Dec 2026 19:00:00 GMT"),
    ))
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"resetnote": lambda: current})
    _, pending = monitor.collect(state)
    assert len(pending) == 2
    forecast, rollout = pending
    assert "Reset previsto" in discord_event_payload(*forecast)["content"]
    payload = discord_event_payload(*rollout)
    assert "Reset em andamento" in payload["content"]
    assert "Confira seu saldo" in payload["content"]
    assert rollout[0]["scope"] == "unknown"
    assert "conclusão global" in payload["embeds"][0]["description"]
    for event, *_ in pending:
        assert event["status"] == "likely" and event["expected_at"] is None
        monitor.mark_notified(event)
    assert monitor.collect(state) == ([], [])
    current[:] = codex.parse_resetnote(feed(item()))
    _, pending = monitor.collect(state)
    confirmed, = pending
    assert confirmed[0] is rollout[0] and confirmed[3]
    assert "Reset confirmado" in discord_event_payload(*confirmed)["content"]
    assert forecast[0]["status"] == "likely"


def test_valid_feed_may_have_no_recent_items():
    assert codex.parse_resetnote(feed()) == []
    assert codex.parse_resetnote(feed(item(
        "Reset mostly rolled out", "Tibo reported that the reset had mostly propagated.",
        posted="Fri, 11 Dec 2026 10:00:00 GMT",
    ))) == []
    assert codex.parse_resetnote(feed(item(posted="Sun, 15 Nov 2026 10:00:00 GMT"))) == []
    assert codex.parse_resetnote(feed(item(posted="Mon, 21 Dec 2026 10:00:00 GMT"))) == []
    assert codex.parse_resetnote(feed(item(
        "Day 4 · Reset announced", "A follow-up reply says it applies the next day.",
        posted="Fri, 11 Dec 2026 10:00:00 GMT",
    ))) == []


def test_large_or_non_utf8_feed_is_rejected():
    with pytest.raises(ValueError):
        codex.parse_resetnote(feed(item(description="x" * 262144)))
    with pytest.raises(ValueError):
        codex.parse_resetnote(feed(item()).decode().encode("utf-16"))


@pytest.mark.parametrize("xml", [
    b"<html>offline</html>", b"<rss><channel>", b"<rss><channel/></rss>",
    b'<!DOCTYPE rss [<!ENTITY x "text">]>' + feed(item()),
    feed(item(posted="Sat, 19 Dec 2026 22:00:00")),
    feed(item(posted="invalid")), feed(item(guid="../123")),
    feed(item(link="https://example.org/en/#r-123")), feed(item(link=BASE + "#r-456")),
    feed("<item/>"),
])
def test_malformed_or_untrusted_feed_is_a_source_failure(xml):
    with pytest.raises(ValueError):
        codex.parse_resetnote(xml)


def test_retired_domain_is_no_longer_contacted(monkeypatch):
    assert "codexreset" not in monitor.SOURCE_FETCHERS
    assert monitor.SOURCE_FETCHERS["resetnote"] is codex.fetch_resetnote
    assert SOURCE_NAMES["resetnote"] == "ResetNote"
    assert "codexreset.org" not in PUBLIC_HOSTS
    monkeypatch.setattr(requests, "get", lambda *a, **kw: pytest.fail("unexpected request"))
    with pytest.raises(requests.exceptions.InvalidURL):
        get_public("https://codexreset.org/", timeout=1)


def test_retire_only_old_health_without_replaying_or_claiming_recovery(tmp_path, monkeypatch):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "alerts.json")
    monkeypatch.setenv("TEST_DISCORD", "false")
    monkeypatch.setattr(monitor, "send_discord", lambda _: pytest.fail("unexpected alert"))
    old = {
        "id": "legacy", "type": "automatic_reset", "status": "confirmed",
        "sources": [{"source_kind": "tracker", "created_at": "2026-11-10T12:00:00Z"}],
        "notified_statuses": ["confirmed"], "anchor_at": "2026-11-10T12:00:00Z",
    }
    state_store.save_state({
        "initialized": True, "events": [old], "seen_signal_fingerprints": ["old"],
        "health": {
            "codexreset": {"consecutive_failures": 100, "degraded_alert_sent": True},
            "other": {"consecutive_failures": 1},
        },
    })
    before = state_store.STATE_PATH.read_bytes()
    assert "codexreset" not in state_store.load_state()["health"]
    assert state_store.STATE_PATH.read_bytes() == before

    def offline():
        raise requests.Timeout()

    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"resetnote": offline})
    monitor.main()
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"resetnote": lambda: codex.parse_resetnote(feed(item()))})
    monitor.main()
    monitor.main()
    state = state_store.load_state()
    assert state["version"] == 2 and "old" in state["seen_signal_fingerprints"]
    assert state["health"]["other"]["consecutive_failures"] == 1
    assert state["health"]["resetnote"]["consecutive_failures"] == 0
    original, imported = state["events"]
    assert original == old
    assert event_date(original) == parse_dt("2026-11-10T12:00:00Z")
    assert imported["notified_statuses"] == ["confirmed"]
    assert event_date(imported) is None
    assert event_time(imported)[1] == "Não informado pela fonte"


def test_new_confirmation_updates_same_guid_even_after_18_hours(monkeypatch):
    state = {"initialized": True, "events": []}
    current = []
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"resetnote": lambda: current})
    assert monitor.collect(state) == ([], [])
    current[:] = codex.parse_resetnote(feed(item(
        "Reset announced", "A follow-up reply says it applies the next day.",
        posted="Fri, 18 Dec 2026 20:00:00 GMT",
    )))
    _, pending = monitor.collect(state)
    (event, _, _, _), = pending
    assert event["status"] == "likely"
    monitor.mark_notified(event)
    # Uma notícia mais próxima não pode roubar a confirmação deste GUID.
    state["events"].append({
        "id": "other", "type": "automatic_reset", "status": "confirmed", "scope": "unknown",
        "anchor_at": "2026-12-19T21:15:00Z", "sources": [],
    })
    current[:] = codex.parse_resetnote(feed(item()))
    _, pending = monitor.collect(state)
    (updated, _, _, upgraded), = pending
    assert updated is event and upgraded and event["status"] == "confirmed"
    assert len(state["events"]) == 2 and len(event["sources"]) == 1
    monitor.mark_notified(event)
    assert monitor.collect(state) == ([], [])


def test_distinct_resetnote_entries_keep_their_own_ids(monkeypatch):
    state = {"initialized": True, "health": {"resetnote": {"last_success": NOW.isoformat()}}}
    entries = codex.parse_resetnote(feed(item(guid="111"), item(guid="222")))
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"resetnote": lambda: entries})
    _, pending = monitor.collect(state)
    assert len(pending) == 2
    assert len({e["id"] for e in state["events"]}) == 2


SCHEDULE = """
<aside id="reset-schedule">
  <strong>Official reset forecast</strong>
  <p class="reset-schedule-time">Expected by · <time datetime="2026-12-20T16:00:00-08:00">4 PM</time></p>
  <p class="reset-schedule-published">Announced · <time datetime="2026-12-19T16:00:00.000Z">4 PM</time></p>
  <a href="https://x.com/thsottiaux/status/456">View official post</a>
</aside>"""
ARCHIVE = """
<section id="announcements"><h2>Codex reset announcements</h2>
  <article data-reset-id="111">Dec 14, 2026 10:21 PM GMT+0 6 days ago Back to 100%.
    Related posts Reset landing tomorrow.</article>
</section>"""
MIXED_POST = """
<section id="announcements"><article data-reset-id="111">
  Dec 20, 2026 1:20 AM GMT+0 10 hours ago
  <blockquote cite="https://x.com/thsottiaux/status/456">
    Plus reset got a bit stuck, but done now. Tomorrow there is another one to celebrate the weekend.
    Lands by 4pm PST. https://t.co/example
  </blockquote>
  <details>Related posts Reset landing tomorrow by 2pm PST.</details>
</article></section>"""


def tracker_page(monkeypatch, html):
    def get(url, **kwargs):
        assert url == codex.WILL_CODEX_RESETS_URL
        result = requests.Response()
        result._content = html.encode()
        result.encoding = "utf-8"
        return result

    monkeypatch.setattr(codex, "get_public", get)
    return codex.fetch_willcodexresets()


def test_mixed_post_adds_deadline_to_existing_forecast_and_reminds_once(monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "alerts.json")
    monkeypatch.setenv("TEST_DISCORD", "false")
    sent = []
    monkeypatch.setattr(monitor, "send_discord", sent.append)
    notes = codex.parse_resetnote(feed(item(
        "Reset announced", "Checking application reports after the announcement.",
        guid="456", posted="Sun, 20 Dec 2026 01:20:00 GMT",
    )))
    # A versão anterior já entregou a confirmação do arquivo e a previsão do RSS.
    tracker = tracker_page(monkeypatch, MIXED_POST.replace("cite=", "data-cite="))
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {
        "willcodexresets": lambda: tracker, "resetnote": lambda: notes,
    })
    monitor.main()
    previous, forecast = state_store.load_state()["events"]
    assert previous["notified_statuses"] == ["confirmed"]
    assert forecast["notified_statuses"] == ["likely"] and forecast["expected_at"] is None

    tracker[:] = tracker_page(monkeypatch, MIXED_POST)
    monitor.main()
    confirmed, updated = state_store.load_state()["events"]
    assert sent == [] and confirmed == previous
    assert updated["id"] == forecast["id"] and updated["status"] == "likely"
    # À 01h20 UTC ainda era dia 19 na Califórnia.
    assert updated["expected_at"] == "2026-12-21T00:00:00+00:00"
    assert updated["sources"][-1]["reset_post_id"] == "456"
    assert event_time(updated) == ("Prazo previsto para o reset", "20/12/2026 21:00 BRT")
    assert reminder_window(updated, parse_dt("2026-12-20T22:59Z")) is None
    assert reminder_window(updated, parse_dt("2026-12-20T23:00Z"))
    monkeypatch.setattr(monitor, "utc_now", lambda: parse_dt("2026-12-20T23:07Z"))
    monitor.main()
    monitor.main()
    reminder, = sent
    assert "Até 20/12/2026 21:00 BRT" in reminder["content"]


@pytest.mark.parametrize("original,invalid", [
    ("thsottiaux", "another_author"),
    ("https://x.com/", "https://example.org/"),
    ("/status/456", "/status/111"),
    ("/status/456", "/status/not-a-post"),
    ("Tomorrow there is another one", "Tomorrow there might be another one"),
    ("4pm PST.", "4pm PST?"),
    ("4pm PST", "4pm"),
    ("4pm PST", "19pm PST"),
    ("Dec 20", "Dec 18"),
    ("Dec 20", "Dec 21"),
])
def test_untrusted_or_expired_next_reset_keeps_only_completion(monkeypatch, original, invalid):
    completion, = tracker_page(monkeypatch, MIXED_POST.replace(original, invalid))
    assert completion.reset_post_id == "111" and assess_signal(completion).status == "confirmed"


def test_explicit_schedule_takes_priority_over_mixed_post(monkeypatch):
    banner = SCHEDULE.replace("T16:00:00-08:00", "T17:00:00-08:00")
    _, forecast = tracker_page(monkeypatch, banner + MIXED_POST)
    assert forecast.reset_post_id == "456" and forecast.expected_by == "2026-12-21T01:00:00+00:00"


def test_plus_completion_after_deadline_only_confirms_previous_reset(monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "alerts.json")
    monkeypatch.setenv("TEST_DISCORD", "false")
    sent = []
    monkeypatch.setattr(monitor, "send_discord", sent.append)
    tracker = tracker_page(monkeypatch, SCHEDULE + ARCHIVE)
    notes = codex.parse_resetnote(feed(item(
        "Reset announced", "Checking application reports after the announcement.", guid="456",
    )))
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {
        "willcodexresets": lambda: tracker, "resetnote": lambda: notes,
    })
    monitor.main()
    original = state_store.load_state()["events"][-1]
    assert original["expected_at"] == "2026-12-21T00:00:00+00:00"
    assert sent == []

    later = parse_dt("2026-12-21T02:00:00Z")
    monkeypatch.setattr(codex, "utc_now", lambda: later)
    monkeypatch.setattr(monitor, "utc_now", lambda: later)
    monkeypatch.setattr(monitor, "iso_now", lambda: later.isoformat())
    monkeypatch.setattr(events, "iso_now", lambda: later.isoformat())
    notes[:] = codex.parse_resetnote(feed(item(
        "Reset announced", "Checking application reports after the announcement.",
        guid="789", posted="Mon, 21 Dec 2026 01:20:00 GMT",
    )))
    # O RSS já anunciou o próximo reset. O arquivo associa a conclusão ao anterior.
    monitor.main()
    assert len(sent) == 1 and "Reset previsto" in sent[0]["content"]
    tracker[:] = tracker_page(monkeypatch, """
        <section id="announcements"><article data-reset-id="456">
          Dec 21, 2026 1:20 AM GMT+0 Plus reset got a bit stuck, but done now.
          Tomorrow there is another one. Lands by 4pm PST.
        </article></section>""")
    monitor.main()
    monitor.main()
    assert len(sent) == 2
    assert "Reset confirmado · Sem ação manual · Plus" in sent[1]["content"]
    assert "Previsão anterior confirmada" in sent[1]["embeds"][0]["description"]
    _, confirmed, upcoming = state_store.load_state()["events"]
    assert confirmed["id"] == original["id"]
    assert confirmed["notified_statuses"] == ["likely", "confirmed"]
    assert confirmed["expected_at"] == original["expected_at"]
    assert event_date(confirmed) is None
    assert upcoming["status"] == "likely"


@pytest.mark.parametrize("plan,statement", [
    ("Plus", "got a bit stuck, but done now"),
    ("Pro", "was stuck but it's done now"),
    ("Business", "is done now"),
])
def test_tracker_completion_does_not_inherit_tomorrows_deadline(plan, statement):
    signal, = codex.parse_willcodexresets(
        f"Dec 20, 2026 1:20 AM GMT+0 {plan} reset {statement}. Another reset tomorrow by 4pm PST."
    )
    result = assess_signal(signal)
    assert result.status == "confirmed" and result.scope == f"plans:{plan.lower()}"
    assert result.expected_at is None


@pytest.mark.parametrize("text", [
    "Plus reset got a bit stuck, but done now?",
    "Plus reset is done now?",
    "Plus reset got a bit stuck, but not done now.",
    "Plus reset got a bit stuck. The fix is done now.",
    "Plus reset got a bit stuck, but done now. Pending confirmation.",
    "My Plus reset is done now.",
])
def test_tracker_does_not_infer_plus_completion_from_ambiguous_text(text):
    signal, = codex.parse_willcodexresets(f"Dec 20, 2026 1:20 AM GMT+0 {text}")
    assert assess_signal(signal).status is None


def test_schedule_enriches_the_correct_v2_event_without_replaying_alerts(monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "alerts.json")
    notes = codex.parse_resetnote(feed(
        item("Reset announced", "Checking application reports after the announcement.", guid="456",
             posted="Sat, 19 Dec 2026 16:00:00 GMT"),
        item("Reset mostly rolled out", "Tibo reported that the reset had mostly propagated.", guid="123",
             posted="Sat, 19 Dec 2026 13:00:00 GMT"),
    ))
    # O estado v2 anterior já entregou os dois avisos e leu o arquivo sem o banner.
    old, = codex.parse_willcodexresets("Dec 14, 2026 10:21 PM GMT+0 6 days ago Back to 100%.")
    tracker = [old]
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {
        "willcodexresets": lambda: tracker, "resetnote": lambda: notes,
    })
    state = {}
    assert monitor.collect(state) == ([], [])
    state_store.save_state(state)
    state = state_store.load_state()
    _, forecast, rollout = state["events"]
    original_id = forecast["id"]
    tracker[:] = tracker_page(monkeypatch, SCHEDULE + ARCHIVE)
    assert monitor.collect(state) == ([], [])
    assert len(state["events"]) == 3 and forecast["id"] == original_id
    assert forecast["expected_at"] == "2026-12-21T00:00:00+00:00"
    assert rollout["expected_at"] is None
    date, = public_dates(state["events"], NOW)
    assert date["kind"] == "likely" and date["at"] == event_date(forecast).timestamp()
    assert reminder_window(forecast, parse_dt("2026-12-20T23:05Z"))
    assert monitor.collect(state) == ([], [])

    # A confirmação do arquivo pode vir mais de 18 h depois do anúncio.
    tracker[:] = tracker_page(monkeypatch, ARCHIVE.replace("111", "456").replace(
        "Dec 14, 2026 10:21 PM", "Dec 20, 2026 11:40 AM"))
    _, pending = monitor.collect(state)
    (updated, _, _, upgraded), = pending
    assert updated is forecast and upgraded and updated["status"] == "confirmed"
    assert event_date(updated) is None
    assert reminder_window(updated, parse_dt("2026-12-20T23:05Z")) is None
    assert rollout["status"] == "likely"


def test_forecast_first_then_rss_reschedule_and_retry_reminder(monkeypatch, tmp_path):
    monkeypatch.setattr(state_store, "STATE_PATH", tmp_path / "alerts.json")
    monkeypatch.setenv("TEST_DISCORD", "false")
    state_store.save_state({"initialized": True, "health": {"resetnote": {"last_success": NOW.isoformat()}}})
    notes = codex.parse_resetnote(feed(item(
        "Reset announced", "Checking application reports after the announcement.", guid="456",
        posted="Sat, 19 Dec 2026 16:00:00 GMT",
    )))
    tracker = tracker_page(monkeypatch, SCHEDULE)
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {
        "willcodexresets": lambda: tracker, "resetnote": lambda: notes,
    })
    sent = []
    monkeypatch.setattr(monitor, "send_discord", sent.append)
    monitor.main()
    first, = sent
    assert "Reset previsto" in first["content"] and "Até 20/12/2026 21:00 BRT" in first["content"]
    event, = state_store.load_state()["events"]
    assert len(event["sources"]) == 2

    tracker[:] = tracker_page(monkeypatch, SCHEDULE.replace("T16:00:00-08:00", "T17:00:00-08:00"))
    monkeypatch.setattr(monitor, "utc_now", lambda: parse_dt("2026-12-20T23:20Z"))
    monitor.main()
    assert sent == [first]
    updated, = state_store.load_state()["events"]
    assert updated["id"] == event["id"] and updated["expected_at"] == "2026-12-21T01:00:00+00:00"

    def fail(_):
        raise RuntimeError("offline")

    monkeypatch.setattr(monitor, "utc_now", lambda: parse_dt("2026-12-21T00:05Z"))
    monkeypatch.setattr(monitor, "send_discord", fail)
    with pytest.raises(RuntimeError, match="offline"):
        monitor.main()
    monkeypatch.setattr(monitor, "send_discord", sent.append)
    monitor.main()
    monitor.main()
    assert len(sent) == 2 and "Até 20/12/2026 22:00 BRT" in sent[1]["content"]


@pytest.mark.parametrize("original,invalid", [
    ("Official reset forecast", "Community reset forecast"),
    ("Expected by", "Possible date"),
    ("2026-12-20T16:00:00-08:00", "2026-12-20T16:00:00"),
    ("2026-12-20T16:00:00-08:00", "invalid"),
    ("2026-12-20T16:00:00-08:00", "2026-12-20T11:59:00Z"),
    ("2026-12-19T16:00:00.000Z", "2026-12-20T12:05:00Z"),
    ("https://x.com/", "https://example.org/"),
])
def test_bad_forecast_never_hides_or_changes_archive(monkeypatch, original, invalid):
    archived, = tracker_page(monkeypatch, SCHEDULE.replace(original, invalid) + ARCHIVE)
    assert assess_signal(archived).status == "confirmed"
    assert archived.created_at == "2026-12-14T22:21:00+00:00"


def test_first_import_does_not_hide_or_duplicate_a_live_announcement(monkeypatch):
    state = {"initialized": True}
    note, = codex.parse_resetnote(feed(item()))
    current = replace(note, id="other", source_kind="tracker_secondary", text="Back to 100%.",
                      created_at="2026-12-19T21:59:49Z", url=codex.WILL_CODEX_RESETS_URL)
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {
        "willcodexresets": lambda: [current], "resetnote": lambda: [note],
    })
    _, pending = monitor.collect(state)
    (event, signal, _, _), = pending
    assert len(state["events"]) == 1 and len(event["sources"]) == 2
    assert signal.id == "other" and event["notified_statuses"] == []
    monitor.mark_notified(event)
    assert monitor.collect(state) == ([], [])


def test_first_import_preserves_delivery_pending_from_previous_run(monkeypatch):
    state = {"initialized": True}
    note, = codex.parse_resetnote(feed(item()))
    current = replace(note, id="earlier", source_kind="tracker_secondary", text="Back to 100%.")
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"willcodexresets": lambda: [current]})
    _, pending = monitor.collect(state)
    monitor.pending_deliveries(state, pending)
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"resetnote": lambda: [note]})
    _, pending = monitor.collect(state)
    (event, _, _, _), = monitor.pending_deliveries(state, pending)
    assert event["notified_statuses"] == []


def test_first_import_completes_old_prediction_without_a_retroactive_alert(monkeypatch):
    state = {"initialized": True, "events": [{
        "id": "earlier", "type": "automatic_reset", "status": "likely", "scope": "unknown",
        "anchor_at": "2026-12-19T21:15:00Z", "notified_statuses": ["likely"], "sources": [],
    }]}
    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"resetnote": lambda: codex.parse_resetnote(feed(item()))})
    assert monitor.collect(state) == ([], [])
    event, = state["events"]
    assert event["id"] == "earlier" and event["status"] == "confirmed"
    assert event["notified_statuses"] == ["likely", "confirmed"]
