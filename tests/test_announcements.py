from dataclasses import replace

import pytest

from classification import assess_benefits, assess_signal
from common import Signal, parse_dt
from notifications import audience, discord_event_payload, event_time
from sources import claude, codex


def announcement(text, kind="claude_changelog"):
    return Signal("post", kind, "Official", "", text, "https://example.org/post", "2026-12-08T12:00Z")


@pytest.mark.parametrize(("text", "expected"), [
    ("We have reset usage limits for everyone.", "confirmed"),
    ("We’ll reset weekly limits for affected accounts.", "likely"),
    ("Pro subscribers receive a limit reset.", "banked"),
    ("Get 2x usage this weekend.", "promotion"),
    ("Bonus tokens for all paid users.", "promotion"),
    ("We are doubling Claude Code rate limits.", "limit_change"),
    ("We temporarily increased usage limits for the event.", "promotion"),
    ("We reduced usage limits for Pro users.", "limit_change"),
    ("Your usage limits reset every five hours.", None),
    ("Your weekly limits will be reset each week.", None),
    ("We've fixed a bug that showed higher usage limits.", None),
    ("We will not reset usage limits for all users.", None),
    ("Will usage limits be reset?", None),
    ("This usage promotion ended last week.", None),
    ("How to manage extra usage", None),
    ("Join our developer conference", None),
    ("We have reset the password for all accounts.", None),
])
def test_claude_exception_filter(text, expected):
    assert assess_signal(announcement(text)).status == expected


def test_incident_resolution_does_not_imply_reset():
    signals = claude.parse_incidents({"incidents": [{
        "id": "abc", "name": "Usage limits have been reset",
        "incident_updates": [
            {"id": "1", "body": "We’re investigating rate limit errors.", "created_at": "2026-12-08T10:00Z"},
            {"id": "2", "body": "We will reset usage limits for affected accounts within the next hour.",
             "created_at": "2026-12-08T11:00Z"},
            {"id": "3", "body": "We’ve reset usage limits for affected accounts.",
             "created_at": "2026-12-08T12:00Z"},
        ],
    }]})
    assert [assess_signal(s).status for s in signals] == [None, "likely", "confirmed"]
    assert assess_signal(signals[1]).scope == "affected"
    assert assess_signal(signals[1]).expected_at == "2026-12-08T12:00:00+00:00"
    assert signals[2].url == "https://status.claude.com/incidents/abc"
    assert claude.parse_incidents({"incidents": []}) == []
    with pytest.raises(ValueError):
        claude.parse_incidents({})


def test_changelog_only_accepts_dated_official_entries():
    signals = claude.parse_changelog("""
        <main><article>Dec 5, 2026 <a href="/changelog/limits">Weekly limits</a>
        We doubled usage limits for Pro and Max plans.</article>
        <article>Dec 1, 2026 <a href="//evil.example/changelog/fake">Free credits</a></article></main>
    """)
    assert len(signals) == 1
    assert signals[0].url == "https://claude.com/changelog/limits"
    assessment = assess_signal(signals[0])
    assert assessment.status == "limit_change"
    assert audience(assessment.scope) == "Pro, Max"
    with pytest.raises(ValueError):
        claude.parse_changelog("<main>Challenge</main>")


def test_offers_are_discovered_without_following_untrusted_links():
    assert claude.offer_links("""<main>
        <a href="/en/articles/12-launch-offer">Launch offer</a>
        <a href="/en/articles/36-coupons">How can I get a promotion?</a>
        <a href="//evil.example/en/articles/13">Bonus</a>
        <a href="https://support.claude.com.evil.example/en/articles/14">Bonus</a>
        <a href="/en/articles/30">Usage limits</a>
        </main>""") == ["https://support.claude.com/en/articles/12-launch-offer"]
    with pytest.raises(ValueError):
        claude.offer_links("<main/>")


def test_promotion_window_and_optional_manual_benefit_have_separate_actions():
    offer = claude.parse_offer("""
        <h1>Holiday usage promotion</h1><time datetime="2026-12-08T10:00Z"></time>
        <article>From December 21, 2026 at 11am PT to January 3, 2027 at 4pm PT,
        eligible users get 2x usage. The increase applies automatically.
        Some accounts also get one limit reset.</article>
    """, "https://support.claude.com/en/articles/42")
    promo, manual = assess_benefits(offer)
    assert (promo.status, manual.status) == ("promotion", "banked")
    assert promo.expected_at == "2026-12-21T19:00:00+00:00"
    assert event_time(vars(promo)) == (
        "Período da oferta", "21/12/2026 16:00 BRT até 03/01/2027 21:00 BRT"
    )
    assert manual.expected_at is None
    payload = discord_event_payload(vars(manual), offer, manual)
    assert "Claude" in payload["content"] and "Reset for free" in payload["embeds"][0]["description"]


def test_codex_official_benefits_ignore_random_community_claims():
    post = announcement("We doubled Codex usage limits for all paid users.", "community")
    assert assess_signal(post).status is None
    assert assess_signal(replace(post, username="OpenAI_Support")).status == "limit_change"
    assert assess_signal(announcement("Enjoy 2x usage this weekend.", "tracker_tibo")).status == "promotion"


@pytest.mark.parametrize("text", [
    "An OpenAI-granted banked reset is a credit saved to your account.",
    "A global reset can change your next refresh time.",
    "Here is how a global reset at 10 am works.",
])
def test_help_definitions_do_not_trigger_notifications(text):
    assert assess_signal(announcement(text, "help")).status is None


def test_current_tracker_dates_and_relative_labels(monkeypatch):
    monkeypatch.setattr(codex, "utc_now", lambda: parse_dt("2026-12-21T12:00Z"))
    page = ("We track Codex reset announcements, stay tuned. Dec 19, 2026 10:21 PM GMT+0 "
            "Codex reset announcements One card per event. Dec 19, 2026 10:21 PM GMT+0 "
            "1 day ago Back to 100%. Related posts Reset landing tomorrow by 4pm PST. "
            "Dec 12, 2026 4:09 AM GMT+0 banked reset")
    signal, = codex.parse_willcodexresets(page)
    later, = codex.parse_willcodexresets(page.replace("1 day ago", "2 days ago"))
    assert signal.created_at == "2026-12-19T22:21:00+00:00"
    assert signal.id == later.id
    assert assess_signal(signal).status == "confirmed"
    assert "tomorrow" not in signal.text


def test_slow_community_requests_fall_back_to_search_results(monkeypatch):
    class Search:
        status_code = 200

        def raise_for_status(self):
            pass

        def json(self):
            return {"posts": [{
                "id": 11, "topic_id": 3, "created_at": "2026-12-01T09:00Z",
                "username": "OpenAI_Support",
                "blurb": "We will reset Codex usage limits for all paid users.",
            }]}

    def request(url, **kwargs):
        assert url.endswith("/search.json")
        return Search()

    clock = iter([0, 80])
    monkeypatch.setattr(codex, "monotonic", lambda: next(clock))
    monkeypatch.setattr(codex, "is_recent", lambda *args, **kwargs: True)
    monkeypatch.setattr(codex.requests, "get", request)
    post, = codex.fetch_community()
    assert assess_signal(post).status == "likely"
