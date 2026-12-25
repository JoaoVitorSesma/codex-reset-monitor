"""Public Codex sources and history parsers."""
from __future__ import annotations

import re
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from time import monotonic
from xml.etree import ElementTree

import requests
from bs4 import BeautifulSoup

from common import Signal, clean_text, is_recent, parse_dt, sha, utc_now
from sources.http import get_public

HELP_URL = "https://help.openai.com/en/articles/20001498-how-banked-codex-resets-work"
COMMUNITY_BASE = "https://community.openai.com"
CODEXRESET_URL = "https://codexreset.org/"
CODEXRESET_HISTORY_URL = "https://codexreset.org/codex-reset-history"
WILL_CODEX_RESETS_URL = "https://willcodexresets.com/"
RESETNOTE_BASE = "https://codexreset.postharness.com/en/"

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


def _tracker_signal(kind: str, title: str, created: datetime, body: str, raw: str) -> Signal:
    status_word = "confirmed" if kind in {"forced reset", "compensation"} else "banked"
    signal_text = f"{status_word} {kind}. {title}. {body}"
    return Signal(
        id=f"tracker-{sha(raw)[:20]}",
        source_kind="tracker",
        source_name="codexreset.org",
        title=title,
        text=signal_text,
        raw=raw,
        username="codexreset.org",
        created_at=created.isoformat(),
        url=CODEXRESET_HISTORY_URL,
    )


def parse_tracker_history_loose(text: str) -> list[Signal]:
    """Fallback parser resilient to tracker heading/markup changes."""
    normalized = re.sub(r"\s+", " ", text)
    date_pattern = re.compile(
        r"(?P<date>[A-Z][a-z]{2,8} \d{1,2}, \d{4} at \d{1,2}:\d{2} [AP]M UTC)",
        flags=re.I,
    )
    signals: list[Signal] = []
    seen_dates: set[str] = set()

    for match in date_pattern.finditer(normalized):
        created = parse_dt(match.group("date"))
        if not created or created < utc_now() - timedelta(days=21):
            continue

        before = normalized[max(0, match.start() - 320):match.start()]
        after = normalized[match.end():match.end() + 1500]
        context = f"{before} {after}"
        lower = context.lower()

        if "reset" not in lower or "codex" not in lower:
            continue

        nearby_before = before[-260:].lower()
        nearby_after = after[:600].lower()
        if "banked reset" in nearby_before or "banked reset" in nearby_after:
            kind = "banked reset"
        elif "compensation" in nearby_before or "compensation" in nearby_after:
            kind = "compensation"
        else:
            kind = "forced reset"

        title_match = re.search(
            r"(Global Codex[^.]{0,120}(?:reset|compensation)|[^.]{0,80}banked reset|[^.]{0,80}hard reset)",
            before[-260:] + " " + after[:260],
            flags=re.I,
        )
        title = clean_text(title_match.group(1)) if title_match else (
            "Codex banked reset" if kind == "banked reset" else "Global Codex quota reset"
        )
        body = clean_text(after)[:1800]
        date_key = created.isoformat()
        if date_key in seen_dates:
            continue
        seen_dates.add(date_key)
        raw = f"{kind} {title} {match.group('date')} {body}"
        signals.append(_tracker_signal(kind, title, created, body, raw))

    return signals[:12]


def parse_tracker_history(text: str) -> list[Signal]:
    normalized = re.sub(r"\s+", " ", text)
    entry_pattern = re.compile(
        r"(?P<kind>forced reset|banked reset|compensation)\s+"
        r"(?P<title>(?:Global Codex[^.]{0,100}reset|[^.]{0,100}banked reset|[^.]{0,100}hard reset|[^.]{0,100}reset))\s+"
        r"(?P<date>[A-Z][a-z]+ \d{1,2}, \d{4} at \d{1,2}:\d{2} [AP]M UTC)\s+"
        r"(?P<body>.*?)(?=(?:forced reset|banked reset|compensation)\s+|\Z)",
        flags=re.I,
    )

    signals: list[Signal] = []
    for match in list(entry_pattern.finditer(normalized))[:12]:
        created = parse_dt(match.group("date"))
        if not created or created < utc_now() - timedelta(days=21):
            continue
        kind = match.group("kind").lower()
        title = clean_text(match.group("title"))
        body = clean_text(match.group("body"))[:1800]
        signals.append(_tracker_signal(kind, title, created, body, match.group(0)))

    return signals or parse_tracker_history_loose(text)

def parse_tracker_tibo(text: str) -> list[Signal]:
    normalized = re.sub(r"\s+", " ", text)
    matches = re.finditer(r"Tibo Sottiaux\s*@thsottiaux(?P<body>.{0,1400})", normalized, flags=re.I)
    signals: list[Signal] = []
    for match in matches:
        body = match.group("body")
        body = re.split(
            r"(?:OpenAI\s*@OpenAI|Romain Huet\s*@|Greg Brockman\s*@|Sam Altman\s*@|Codex reset timeline)",
            body,
            maxsplit=1,
            flags=re.I,
        )[0]
        body = clean_text(body)
        if not re.search(r"reset|limit|usage|credit|tokens?", body, re.I):
            continue
        signals.append(Signal(
            id=f"tracker-tibo-{sha(body)[:20]}",
            source_kind="tracker_tibo",
            source_name="Tibo via codexreset.org",
            title="Latest monitored Tibo signal",
            text=body,
            raw=body,
            username="thsottiaux",
            created_at="",  # This excerpt has no reliable publication timestamp.
            url=CODEXRESET_URL,
        ))
    return signals[:3]


def fetch_codexreset() -> list[Signal]:
    history_response = get_public(CODEXRESET_HISTORY_URL, timeout=30)
    history_text = BeautifulSoup(history_response.text, "html.parser").get_text(" ", strip=True)

    home_response = get_public(CODEXRESET_URL, timeout=30)
    home_text = BeautifulSoup(home_response.text, "html.parser").get_text(" ", strip=True)

    signals = parse_tracker_history(history_text)
    signals.extend(parse_tracker_tibo(home_text))
    if not signals:
        raise RuntimeError("tracker responded but no supported reset/Tibo signals were parsed")
    return signals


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
    if (root.tag != "rss" or channel is None or channel.findtext("link") != RESETNOTE_BASE
            or channel.findtext("title") != "ResetNote: Codex reset history"):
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
        if now - timedelta(days=21) <= posted <= now:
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


def fetch_willcodexresets() -> list[Signal]:
    response = get_public(WILL_CODEX_RESETS_URL, timeout=30)
    text = BeautifulSoup(response.text, "html.parser").get_text(" ", strip=True)
    signals = parse_willcodexresets(text)
    if not signals:
        raise RuntimeError("secondary tracker responded but latest reset announcement was not parsed")
    return signals
