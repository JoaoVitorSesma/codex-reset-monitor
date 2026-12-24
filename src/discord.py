"""Deliver a notification through the configured Discord webhook."""
from __future__ import annotations

import os
import re
from urllib.parse import urlsplit, urlunsplit

import requests


def webhook_base(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def send_discord(payload: dict) -> dict:
    """Só confirma a entrega quando o Discord devolve a mensagem com seu ID."""
    url = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
    if not url:
        raise RuntimeError("Configure o segredo DISCORD_WEBHOOK_URL")
    try:
        if urlsplit(url).scheme != "https":
            raise ValueError
        response = requests.post(
            webhook_base(url),
            params={"wait": "true"},
            json=payload,
            timeout=20,
            allow_redirects=False,
        )
        response.raise_for_status()
    except (requests.RequestException, ValueError) as exc:
        # Requests exceptions can include the full webhook URL.
        raise RuntimeError(f"Falha na entrega ao Discord ({type(exc).__name__})") from None
    try:
        message = response.json()
    except ValueError:
        message = None
    message_id = message.get("id") if isinstance(message, dict) else None
    if response.status_code != 200 or not isinstance(message_id, str) or not re.fullmatch(r"[1-9][0-9]*", message_id):
        raise RuntimeError("Falha na entrega ao Discord (sem confirmação da mensagem)")
    return message
