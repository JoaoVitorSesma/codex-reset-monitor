import json

import pytest
import requests

import monitor
from sources import claude, codex
from sources.http import MAX_REDIRECTS, get_public


def response(url, status, location=None):
    result = requests.Response()
    result.url = url
    result.status_code = status
    if location is not None:
        result.headers["Location"] = location
    return result


def test_same_host_redirect_uses_only_the_new_query(monkeypatch):
    calls = []

    def get(url, **kwargs):
        assert kwargs["allow_redirects"] is False
        calls.append((url, kwargs["params"]))
        if len(calls) == 1:
            return response(url, 302, "/next?lang=en")
        return response(url, 200)

    monkeypatch.setattr(requests, "get", get)
    get_public(claude.HELP, "/first", params={"q": "offers"}, timeout=12)
    assert calls == [(claude.HELP + "/first", {"q": "offers"}), (claude.HELP + "/next?lang=en", None)]


@pytest.mark.parametrize(
    "target",
    [
        "http://support.claude.com/article",
        "//other.example/article",
        "https://support.claude.com.other.example/",
        "https://user@support.claude.com/",
        "https://support.claude.com:8443/",
        codex.HELP_URL,
    ],
)
def test_rejects_foreign_article_and_second_redirect_before_contact(monkeypatch, target):
    calls = []

    def get(url, **kwargs):
        assert kwargs["allow_redirects"] is False
        calls.append(url)
        return response(url, 307, "/next" if len(calls) == 1 else target)

    monkeypatch.setattr(requests, "get", get)
    with pytest.raises(requests.exceptions.InvalidURL):
        get_public(claude.HELP, target, timeout=12)
    assert not calls
    with pytest.raises(requests.exceptions.InvalidURL):
        get_public(claude.HELP, timeout=12)
    assert calls == [claude.HELP, claude.HELP + "/next"]


def test_redirect_loop_and_unexpected_origin_are_bounded(monkeypatch):
    calls = []

    def get(url, **kwargs):
        calls.append(url)
        return response(url, 301, "/loop")

    monkeypatch.setattr(requests, "get", get)
    with pytest.raises(requests.exceptions.InvalidURL):
        get_public("https://unknown.example", timeout=10)
    with pytest.raises(requests.TooManyRedirects):
        codex.fetch_help()
    assert len(calls) == MAX_REDIRECTS + 1


def test_community_ignores_non_numeric_post_link(monkeypatch):
    def get(url, **kwargs):
        assert url.endswith("/search.json")
        result = response(url, 200)
        result._content = b'{"posts":[{"id":"bad/path","topic_id":5}]}'
        return result

    monkeypatch.setattr(requests, "get", get)
    monkeypatch.setattr(codex, "is_recent", lambda *args, **kwargs: True)
    assert codex.fetch_community() == []


@pytest.mark.parametrize("error,category", [
    (requests.Timeout("PRIVATE"), "tempo de espera esgotado"),
    (requests.HTTPError("PRIVATE", response=response("https://example.org/PRIVATE", 503)), "HTTP 503"),
    (ValueError("PRIVATE"), "resposta inesperada"),
    (RuntimeError("PRIVATE"), "falha na coleta"),
])
def test_source_errors_never_expose_remote_text(monkeypatch, capsys, error, category):
    def fail():
        raise error

    monkeypatch.setattr(monitor, "SOURCE_FETCHERS", {"test": fail})
    now = monitor.parse_dt("2026-12-01T12:00:00Z")
    monkeypatch.setattr(monitor, "utc_now", lambda: now)
    monkeypatch.setattr(monitor, "iso_now", lambda: now.isoformat())
    state = {}
    for _ in range(3):
        alerts, _ = monitor.collect(state)
    assert alerts == [("test", False)]
    assert state["health"]["test"]["last_error"] == category
    output = capsys.readouterr()
    assert category in output.err
    assert "PRIVATE" not in output.out + output.err + json.dumps(state)
