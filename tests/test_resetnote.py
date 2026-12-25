from xml.sax.saxutils import escape

import pytest
import requests

from classification import assess_signal
from common import parse_dt
from sources import codex

NOW = parse_dt("2026-12-20T12:00:00Z")
BASE = "https://codexreset.postharness.com/en/"


@pytest.fixture(autouse=True)
def fixed_clock(monkeypatch):
    monkeypatch.setattr(codex, "utc_now", lambda: NOW)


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


def test_valid_feed_may_have_no_recent_items():
    assert codex.parse_resetnote(feed()) == []
    assert codex.parse_resetnote(feed(item(posted="Sun, 15 Nov 2026 10:00:00 GMT"))) == []
    assert codex.parse_resetnote(feed(item(posted="Mon, 21 Dec 2026 10:00:00 GMT"))) == []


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
