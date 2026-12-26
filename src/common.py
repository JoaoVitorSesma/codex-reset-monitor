"""Shared signal types, text cleaning and timezone handling."""
from __future__ import annotations

import base64
import hashlib
import html
import re
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from bs4 import BeautifulSoup
from dateutil import parser as dateparser

HEADERS = {
    "User-Agent": "reset-monitor/4.0 (+https://github.com/JoaoVitorSesma/codex-reset-monitor)",
    "Accept": "application/json,text/html;q=0.9,*/*;q=0.8",
}

BRT = ZoneInfo("America/Sao_Paulo")
PACIFIC = ZoneInfo("America/Los_Angeles")


def script_digest(template: str, opening_tag: str) -> str:
    """Inclui os espaços e as quebras de linha do script, como o navegador."""
    script = template.split(opening_tag, 1)[1].split("</script>", 1)[0]
    return base64.b64encode(hashlib.sha256(script.encode("utf-8")).digest()).decode("ascii")


@dataclass
class Signal:
    id: str
    source_kind: str
    source_name: str
    title: str
    text: str
    url: str
    created_at: str
    raw: str = ""
    username: str = ""
    reset_post_id: str | None = None
    expected_by: str | None = None

    @property
    def product(self) -> str:
        return "claude" if self.source_kind.startswith("claude_") else "codex"


@dataclass
class Assessment:
    type: str | None
    status: str | None
    scope: str
    confidence: int
    temporal: str
    certainty: str
    expected_at: str | None = None
    reasons: list[str] = field(default_factory=list)
    summary: str = ""
    expires_at: str | None = None


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def iso_now() -> str:
    return utc_now().isoformat()


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="ignore")).hexdigest()


def clean_text(raw: str) -> str:
    soup = BeautifulSoup(raw or "", "html.parser")
    text = html.unescape(soup.get_text(" ", strip=True))
    return re.sub(r"\s+", " ", text).strip()


def normalize_language(text: str) -> str:
    """Normalize punctuation and common contractions before classification."""
    normalized = (text or "").translate(str.maketrans({
        "’": "'",
        "‘": "'",
        "“": '"',
        "”": '"',
        "–": "-",
        "—": "-",
        "\u00a0": " ",
    }))
    replacements = {
        r"\bwe'll\b": "we will",
        r"\bi'll\b": "i will",
        r"\bthey'll\b": "they will",
        r"\byou'll\b": "you will",
        r"\bwe're\b": "we are",
        r"\bthey're\b": "they are",
        r"\bwe've\b": "we have",
        r"\bi've\b": "i have",
        r"\bwon't\b": "will not",
        r"\bcan't\b": "cannot",
    }
    normalized = normalized.lower()
    for pattern, replacement in replacements.items():
        normalized = re.sub(pattern, replacement, normalized, flags=re.I)
    return re.sub(r"\s+", " ", normalized).strip()


def parse_dt(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        dt = dateparser.parse(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)
    except Exception:
        return None


def is_recent(created_at: str, hours: int = 120) -> bool:
    dt = parse_dt(created_at)
    return bool(dt and dt >= utc_now() - timedelta(hours=hours))


def display_brt(value: str | None) -> str:
    dt = parse_dt(value)
    if not dt:
        return "Não informado"
    return dt.astimezone(BRT).strftime("%d/%m/%Y %H:%M BRT")
