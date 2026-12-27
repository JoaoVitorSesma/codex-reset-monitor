"""Public Codex sources and history parsers."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from time import monotonic
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup, Tag

from classification import next_reset_deadline
from common import Signal, clean_text, is_recent, parse_dt, sha, utc_now
from sources.http import get_public

HELP_URL = "https://help.openai.com/en/articles/20001498-how-banked-codex-resets-work"
COMMUNITY_BASE = "https://community.openai.com"
WILL_CODEX_RESETS_URL = "https://willcodexresets.com/"
RESETNOTE_BASE = "https://codexreset.postharness.com/en/"
OFFICIAL_POST = re.compile(r"https://x\.com/thsottiaux/status/([0-9]{1,24})")

COMMUNITY_QUERIES = [
    "codex reset order:latest",
    "banked reset codex order:latest",
    "global reset codex order:latest",
    '"reset incoming" codex order:latest',
    '"usage limits" codex order:latest',
]


def fetch_help() -> list[Signal]:
    response = get_public(HELP_URL, timeout=30)
    text = clean_text(response.text)
    sentences = re.split(r"(?<=[.!?])\s+", text)
    relevant = [
        sentence.strip()
        for sentence in sentences
        if re.search(r"reset|usage limit|promoti|bonus|credits?", sentence, re.I)
        and len(sentence.strip()) >= 25
    ]
    return [
        Signal(
            id=f"help-{sha(sentence.lower())[:20]}",
            source_kind="help",
            source_name="OpenAI Help Center",
            title="OpenAI Help Center — Codex reset update",
            text=sentence,
            raw=sentence,
            username="OpenAI Help Center",
            created_at="",  # Collection time cannot anchor a relative forecast.
            url=HELP_URL,
        )
        for sentence in relevant
    ]


def fetch_community() -> list[Signal]:
    collected: dict[str, Signal] = {}
    successes = 0
    # Keep room for the other sources and delivery in the five-minute workflow.
    # Discourse search results include a blurb we can use if enrichment is slow.
    detail_deadline = monotonic() + 75
    seen_posts = set()

    for query in COMMUNITY_QUERIES:
        try:
            response = get_public(COMMUNITY_BASE, "/search.json", params={"q": query}, timeout=10)
            data = response.json()
            successes += 1
        except (requests.RequestException, ValueError):
            continue

        topics = {str(t.get("id")): t for t in data.get("topics", [])}
        for post in data.get("posts", []):
            created_at = post.get("created_at", "")
            if not is_recent(created_at, hours=120):
                continue

            post_id = str(post.get("id"))
            topic_id = str(post.get("topic_id"))
            post_number = str(post.get("post_number", 1))
            if post_id in seen_posts or not all(
                re.fullmatch(r"[0-9]+", value) for value in (post_id, topic_id, post_number)
            ):
                continue
            seen_posts.add(post_id)
            username = post.get("username", "")
            topic = topics.get(topic_id, {})
            title = topic.get("title") or f"OpenAI Developer Community post {post_id}"
            raw = post.get("blurb", "")
            text = clean_text(raw)

            if monotonic() < detail_deadline:
                try:
                    full = get_public(COMMUNITY_BASE, f"/posts/{post_id}.json", timeout=6).json()
                    raw = full.get("cooked", raw)
                    text = clean_text(raw)
                    username = full.get("username", username)
                except (requests.RequestException, ValueError):
                    pass

            combined = f"{title} {text}".lower()
            if "codex" not in combined or not re.search(r"reset|limit|usage|credit|tokens?", combined):
                continue

            signal = Signal(
                id=f"community-{post_id}",
                source_kind="community",
                source_name=f"OpenAI Developer Community / {username or 'user'}",
                title=title,
                text=text,
                raw=raw,
                username=username,
                created_at=created_at,
                url=f"{COMMUNITY_BASE}/t/{topic_id}/{post_number}",
            )
            collected[post_id] = signal

    if successes == 0:
        raise requests.RequestException("Todas as consultas à comunidade falharam")
    return list(collected.values())


def parse_resetnote(content: bytes) -> list[Signal]:
    """Lê o RSS em inglês. A data é a da publicação, não a da renovação."""
    if len(content) > 256 * 1024:
        raise ValueError("RSS do ResetNote acima do limite")
    xml = content.decode("utf-8-sig")
    # O feed não precisa de DTD, entidades personalizadas nem outras codificações.
    if "<!DOCTYPE" in xml or "<!ENTITY" in xml or "\x00" in xml:
        raise ValueError("Declaração XML não permitida")
    try:
        root = ElementTree.fromstring(xml)
    except ElementTree.ParseError:
        raise ValueError("RSS do ResetNote inválido") from None

    channel = root.find("channel")
    if (
        root.tag != "rss" or channel is None
        or channel.findtext("link") != RESETNOTE_BASE
        or channel.findtext("title") != "ResetNote: Codex reset history"
    ):
        raise ValueError("Canal inesperado do ResetNote")

    now = utc_now()
    signals = []
    for item in channel.findall("item"):
        guid = item.findtext("guid", "").strip()
        link = f"{RESETNOTE_BASE}#r-{guid}"
        if not re.fullmatch(r"[0-9]{1,24}", guid) or item.findtext("link") != link:
            raise ValueError("Referência inválida do ResetNote")
        title = item.findtext("title", "").strip()
        description = item.findtext("description", "").strip()
        posted = parsedate_to_datetime(item.findtext("pubDate", ""))
        if not title or not description or posted.tzinfo is None:
            raise ValueError("Registro incompleto do ResetNote")
        if not now - timedelta(days=21) <= posted <= now:
            continue
        # Evite alertas atrasados de previsões e liberações parciais no RSS manual.
        if title.lower().endswith(("reset announced", "reset mostly rolled out")) and now - posted > timedelta(days=2):
            continue
        signals.append(Signal(
            id=f"resetnote-{guid}", source_kind="resetnote", source_name="ResetNote",
            title=title, text=description, url=link, created_at=posted.astimezone(timezone.utc).isoformat(),
        ))
    return signals


def fetch_resetnote() -> list[Signal]:
    return parse_resetnote(get_public(RESETNOTE_BASE, "rss.xml", timeout=15).content)


def parse_willcodexresets(text: str) -> list[Signal]:
    normalized = re.sub(r"\s+", " ", text)
    marker = re.search(r"Codex reset announcements(?!,)", normalized, flags=re.I)
    section = normalized[marker.end():] if marker else normalized

    date_pattern = re.compile(
        r"(?P<date>[A-Z][a-z]{2,8} \d{1,2}, \d{4},? \d{1,2}:\d{2} [AP]M) (?:UTC|GMT\+0)\b",
        flags=re.I,
    )
    match = date_pattern.search(section)
    if not match:
        return []

    created = parse_dt(match.group("date"))
    if not created or created < utc_now() - timedelta(days=14):
        return []

    before = section[max(0, match.start() - 80):match.start()].lower()
    after = section[match.end():]
    next_match = date_pattern.search(after)
    if next_match:
        after = after[:next_match.start()]
    body = re.split(
        r"(?:View announcement|Historical intervals|Codex reset history|Related posts|Source\s*:)",
        after,
        maxsplit=1,
        flags=re.I,
    )[0]
    body = re.sub(r"^(?:\d+ (?:minutes?|hours?|days?) ago|just now)\s*", "", clean_text(body))[:1800]
    if "reset" not in body.lower() and not re.search(r"\bback to 100%", body, re.I):
        return []

    kind = "banked" if "banked" in before or "banked" in body.lower() else "regular"
    prefix = "banked reset announcement" if kind == "banked" else "reset announcement"
    signal_text = f"{prefix}. {body}"
    return [Signal(
        id=f"tracker-secondary-{sha(match.group(0) + body)[:20]}",
        source_kind="tracker_secondary",
        source_name="willcodexresets.com",
        title=f"Latest Codex {kind} reset announcement",
        text=signal_text,
        raw=body,
        username="willcodexresets.com",
        created_at=created.isoformat(),
        url=WILL_CODEX_RESETS_URL,
    )]


def _schedule_time(banner: Tag, selector: str, label: str) -> datetime | None:
    row = banner.select_one(selector)
    if not row or not row.get_text(" ", strip=True).startswith(label):
        return None
    clock = row.find("time", datetime=True)
    if not clock:
        return None
    try:
        moment = datetime.fromisoformat(str(clock["datetime"]))
        return moment.astimezone(timezone.utc) if moment.tzinfo else None
    except (ValueError, OverflowError):
        return None


def _forecast_signal(
    post_id: str, announced: datetime | None, deadline: datetime | None, fragment: str,
) -> Signal | None:
    if not announced or not deadline or not announced <= utc_now() < deadline:
        return None
    return Signal(
        id=f"tracker-forecast-{post_id}", source_kind="tracker_secondary",
        source_name="willcodexresets.com", title="Official reset forecast",
        text=f"Reset expected by {deadline.isoformat()}.",
        url=WILL_CODEX_RESETS_URL + fragment, created_at=announced.isoformat(),
        reset_post_id=post_id, expected_by=deadline.isoformat(),
    )


def _reset_forecast(banner: Tag) -> Signal | None:
    heading = banner.find("strong")
    link = banner.find("a", href=True)
    if not heading or heading.get_text(strip=True) != "Official reset forecast" or not link:
        return None
    post = OFFICIAL_POST.fullmatch(str(link["href"]))
    if not post:
        return None
    announced = _schedule_time(banner, ".reset-schedule-published", "Announced")
    deadline = _schedule_time(banner, ".reset-schedule-time", "Expected by")
    return _forecast_signal(post[1], announced, deadline, "#reset-schedule")


def _followup_forecast(article: Tag, archived: Signal) -> Signal | None:
    # O artigo identifica o reset anterior. A citação identifica a nova previsão no RSS.
    quote = article.select_one("blockquote[cite]")
    if not quote:
        return None
    post = OFFICIAL_POST.fullmatch(str(quote["cite"]))
    if not post or post[1] == archived.reset_post_id:
        return None
    deadline = next_reset_deadline(quote.get_text(" ", strip=True), archived.created_at)
    return _forecast_signal(post[1], parse_dt(archived.created_at), deadline, f"#reset-{archived.reset_post_id}")


def fetch_willcodexresets() -> list[Signal]:
    response = get_public(WILL_CODEX_RESETS_URL, timeout=30)
    page = BeautifulSoup(response.text, "html.parser")
    banner = page.select_one("#reset-schedule")
    forecast = _reset_forecast(banner.extract()) if banner else None
    article = page.select_one("#announcements article")
    signals = parse_willcodexresets((article or page).get_text(" ", strip=True))
    if article and signals:
        post_id = str(article.get("data-reset-id", ""))
        if re.fullmatch(r"[0-9]{1,24}", post_id):
            signals[0].reset_post_id = post_id
            if not forecast:
                forecast = _followup_forecast(article, signals[0])
    if forecast:
        signals.append(forecast)
    if not signals:
        raise RuntimeError("secondary tracker responded but latest reset announcement was not parsed")
    return signals
