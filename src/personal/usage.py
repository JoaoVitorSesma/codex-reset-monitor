"""Read only local numeric usage records. Never export messages, paths or IDs."""
from __future__ import annotations

import json
from datetime import datetime, timedelta
from pathlib import Path

from common import BRT
from personal.claude_status import quota


def _rows(path: Path, marker: bytes):
    with path.open("rb") as stream:
        for line in stream:
            if marker not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue  # A session may still be appending the last line.
            if isinstance(row, dict):
                yield row


def _timestamp(row: dict) -> int | None:
    try:
        stamp = datetime.fromisoformat(row["timestamp"])
        return int(stamp.timestamp()) if stamp.tzinfo else None
    except (TypeError, ValueError, KeyError, OverflowError, OSError):
        return None


def _tokens(usage: dict, field: str) -> int:
    n = usage.get(field)
    return n if type(n) is int and n > 0 else 0


def _codex(path: Path, readings: list, after: int, until: int):
    previous = None
    for row in _rows(path, b'"token_count"'):
        payload = row.get("payload")
        if row.get("type") != "event_msg" or not isinstance(payload, dict) or payload.get("type") != "token_count":
            continue
        at = _timestamp(row)
        if not at or not after <= at <= until:
            continue
        limits = payload.get("rate_limits")
        if isinstance(limits, dict) and limits.get("limit_id") in (None, "codex"):
            for key in ("primary", "secondary"):
                window = limits.get(key)
                if not isinstance(window, dict):
                    continue
                period = {300: "5h", 10080: "7d"}.get(window.get("window_minutes"))
                if period:
                    reading = quota("codex", period, at, window.get("used_percent"), window.get("resets_at"))
                    if reading:
                        readings.append(reading)

        info = payload.get("info")
        if not isinstance(info, dict) or not isinstance(info.get("last_token_usage"), dict):
            continue
        cumulative = info.get("total_token_usage")
        # An update of the quota can repeat the previous response's counters.
        if cumulative and cumulative == previous:
            continue
        previous = cumulative
        usage = info["last_token_usage"]
        inputs = _tokens(usage, "input_tokens")
        cached = min(inputs, _tokens(usage, "cached_input_tokens"))
        yield at, (inputs - cached, cached, _tokens(usage, "output_tokens"))


def _claude(path: Path, requests: dict, after: int, until: int):
    for row in _rows(path, b'"usage"'):
        if row.get("type") != "assistant":
            continue
        at = _timestamp(row)
        if not at or not after <= at <= until:
            continue
        message = row.get("message")
        if not isinstance(message, dict):
            continue
        usage = message.get("usage") or {}
        message_id = message.get("id") or row.get("requestId")
        if not isinstance(message_id, str) or not message_id or not isinstance(usage, dict):
            continue
        inputs = _tokens(usage, "input_tokens") + _tokens(usage, "cache_creation_input_tokens")
        counts = inputs, _tokens(usage, "cache_read_input_tokens"), _tokens(usage, "output_tokens")
        # Content blocks from the same streaming response share its cumulative usage.
        if sum(counts) > 0 and (message_id not in requests or sum(counts) > sum(requests[message_id][1])):
            requests[message_id] = at, counts


def _claude_quotas(path: Path, after: int, until: int):
    if not path.is_file():
        return
    with path.open(encoding="utf-8") as f:
        for line in f:
            try:
                rows = json.loads(line)
            except ValueError:
                continue
            if not isinstance(rows, list):
                continue
            for row in rows:
                if not isinstance(row, dict) or row.get("period") not in ("5h", "7d"):
                    continue
                at = row.get("at")
                if type(at) is int and after <= at <= until:
                    point = quota("claude", row["period"], at, row.get("used"), row.get("reset"))
                    if point:
                        yield point


def local_usage(home: Path, snapshots: Path, now: datetime) -> dict:
    """Agrega a atividade local dos últimos 30 dias de Brasília, incluindo hoje.

    Cada dia por produto contém entrada nova, cache lido e saída, nessa ordem.
    As leituras de franquia usam segundos Unix e percentual consumido. Os totais
    podem abranger várias contas no mesmo computador. IDs ficam na deduplicação.
    """
    first = now.astimezone(BRT).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=29)
    after, until = int(first.timestamp()), int(now.timestamp())
    tokens = {"codex": {}, "claude": {}}
    readings = list(_claude_quotas(snapshots, after, until))
    messages = {}
    skipped = 0

    def add(product, at, counts):
        if not sum(counts):
            return
        day = datetime.fromtimestamp(at, BRT).date().isoformat()
        totals = tokens[product].setdefault(day, [0, 0, 0])
        for i, count in enumerate(counts):
            totals[i] += count

    for product, directory in [("codex", ".codex/sessions"), ("claude", ".claude/projects")]:
        folder = home / directory
        for path in folder.rglob("*.jsonl"):
            try:
                if path.is_symlink() or path.stat().st_mtime < after or not path.resolve().is_relative_to(folder.resolve()):
                    continue
                if product == "codex":
                    for at, counts in _codex(path, readings, after, until):
                        add(product, at, counts)
                else:
                    _claude(path, messages, after, until)
            except (OSError, AttributeError, TypeError):
                skipped += 1
    for at, counts in messages.values():
        add("claude", at, counts)

    # Keep the last measurement of each window within each second.
    unique = {(r["product"], r["period"], r["at"]): r for r in readings}
    return {"tokens": tokens, "readings": sorted(unique.values(), key=lambda r: r["at"]), "skipped": skipped}
