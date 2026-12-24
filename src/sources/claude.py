"""Read official Claude announcements, without accessing a user account."""
from __future__ import annotations

import re
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup

from common import HEADERS, Signal, clean_text, parse_dt, sha

STATUS = "https://status.claude.com"
CHANGELOG = "https://claude.com/changelog"
HELP = "https://support.claude.com"
COLLECTIONS = (
    "/en/collections/9811145-account-management",
    "/en/collections/18031876-usage-and-limits",
)


def _get(url: str) -> requests.Response:
    response = requests.get(url, headers=HEADERS, timeout=12)
    response.raise_for_status()
    return response


def parse_incidents(data: dict) -> list[Signal]:
    """Each status update has its own date. Resolution alone says nothing about usage."""
    if not isinstance(data.get("incidents"), list):
        raise ValueError("Claude Status returned an invalid incidents feed")

    signals = []
    for incident in data["incidents"]:
        if not re.fullmatch(r"[a-zA-Z0-9_-]+", incident["id"]):
            continue
        for update in incident["incident_updates"]:
            text = clean_text(update.get("body") or "")
            if not re.search(r"limit|quota|usage|reset|credit|tokens?", text, re.I):
                continue
            created = parse_dt(update.get("created_at"))
            if created:
                signals.append(Signal(
                    id=f"claude-status-{update['id']}",
                    source_kind="claude_status", source_name="Claude Status",
                    title=incident["name"], text=text,
                    url=f"{STATUS}/incidents/{incident['id']}", created_at=created.isoformat(),
                ))
    return signals


def fetch_incidents() -> list[Signal]:
    return parse_incidents(_get(f"{STATUS}/api/v2/incidents.json").json())


def parse_changelog(page: str) -> list[Signal]:
    signals = []
    for entry in BeautifulSoup(page, "html.parser").select("main article"):
        link = entry.find("a", href=re.compile(r"^(?:https://claude\.com)?/changelog/[\w-]+/?$"))
        text = entry.get_text(" ", strip=True)
        day = re.search(r"\b[A-Z][a-z]{2,8} \d{1,2}, \d{4}\b", text)
        if not link or not day or not parse_dt(day.group()):
            continue
        url = urljoin(CHANGELOG, link["href"])
        signals.append(Signal(
            id=f"claude-news-{sha(url)[:20]}",
            source_kind="claude_changelog", source_name="Claude Changelog",
            title=link.get_text(" ", strip=True), text=text,
            url=url, created_at=day.group(),
        ))
    if not signals:
        raise ValueError("No dated articles found in Claude Changelog")
    return signals


def fetch_changelog() -> list[Signal]:
    return parse_changelog(_get(CHANGELOG).text)


def offer_links(page: str) -> list[str]:
    """Only follow public English articles on the original support host."""
    articles = []
    offers = []
    for link in BeautifulSoup(page, "html.parser").select("main a[href]"):
        url = urljoin(HELP, link["href"])
        if not re.fullmatch(r"https://support\.claude\.com/en/articles/\d+(?:-[-\w]+)?", url):
            continue
        articles.append(url)
        title = link.get_text(" ", strip=True)
        if "?" not in title and re.search(
            r"\b(offers?|promotions?|bonus|giveaway|double|2x|free credits|limit resets?)\b", title, re.I
        ):
            offers.append(url)
    if not articles:
        raise ValueError("Claude Help Center collection has no article links")
    return offers


def parse_offer(page: str, url: str) -> Signal:
    doc = BeautifulSoup(page, "html.parser")
    title, article, updated = doc.select_one("h1"), doc.select_one("article"), doc.select_one("time[datetime]")
    if not title or not article or not updated or not parse_dt(updated["datetime"]):
        raise ValueError("Unrecognized Claude offer article")
    # The introduction describes the benefit. FAQs often describe ordinary resets.
    return Signal(
        id=f"claude-help-{sha(url)[:20]}",
        source_kind="claude_help", source_name="Claude Help Center",
        title=title.get_text(" ", strip=True), text=article.get_text(" ", strip=True)[:4500],
        url=url, created_at=updated["datetime"],
    )


def fetch_offers() -> list[Signal]:
    links = {url for path in COLLECTIONS for url in offer_links(_get(HELP + path).text)}
    # The collections also list old offers. Prefer newer article IDs within the request budget.
    newest = sorted(links, key=lambda url: int(url.rsplit("/", 1)[1].split("-")[0]), reverse=True)
    return [parse_offer(_get(url).text, url) for url in newest[:6]]
