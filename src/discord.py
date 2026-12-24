"""Deliver a notification through the configured Discord webhook."""
from __future__ import annotations

import os
from urllib.parse import urlsplit, urlunsplit

import requests


def webhook_base(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def send_discord(payload: dict) -> dict | None:
    url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not url:
        raise RuntimeError("Configure o segredo DISCORD_WEBHOOK_URL")
    try:
        response = requests.post(
            webhook_base(url),
            params={"wait": "true"},
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        # Requests exceptions can include the full webhook URL.
        raise RuntimeError(f"Falha na entrega ao Discord ({type(exc).__name__})") from None
    try:
        return response.json()
    except ValueError:
        return None
