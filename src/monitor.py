"""Orchestrate collection, event persistence and notification delivery."""
from __future__ import annotations

import json
import os
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Iterator
from urllib.parse import urlsplit, urlunsplit

import requests

from agenda import reminder_window
from classification import assess_benefits
from common import Assessment, Signal, iso_now, parse_dt, sha, utc_now
from notifications import discord_event_payload, discord_health_payload, discord_reminder_payload, discord_test_payload
from sources.claude import fetch_changelog, fetch_incidents, fetch_offers
from sources.codex import fetch_codexreset, fetch_community, fetch_help, fetch_willcodexresets

STATE_PATH = Path("state/alerts.json")

# One-time V3 migration: these event IDs were created before the stricter
# announcement gates and are known production false positives. Keeping them
# could cause a future real event to merge into an already-notified bad event.
INVALIDATED_EVENT_IDS = {
    "BANKED-20260924-FBE5313D",
    "BANKED-20260925-1075C70B",
    "RESET-20260924-D029DD5B",
    "RESET-20260923-3F5BF311",
    "RESET-20260927-25183CE0",
}

DISCORD_WEBHOOK_URL = os.environ.get("DISCORD_WEBHOOK_URL", "").strip()
TEST_DISCORD = os.environ.get("TEST_DISCORD", "false").lower() == "true"


HEALTH_FAILURE_THRESHOLD = 3
HEALTH_STALE_MINUTES = 45
MAX_EVENTS = 250
MAX_SOURCE_FINGERPRINTS = 1000


def load_state() -> dict:
    default = {
        "version": 2,
        "initialized": False,
        "seen_signal_fingerprints": [],
        "source_fingerprints": {},
        "events": [],
        "health": {},
    }
    if not STATE_PATH.exists():
        return default

    # Never overwrite a corrupted file with a new, silently initialized baseline.
    raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))

    if raw.get("version") != 2:
        return {
            **default,
            # V2 adds new sources and event clustering, so it deliberately creates
            # a fresh silent baseline on its first normal run.
            "initialized": False,
            "seen_signal_fingerprints": list(raw.get("seen_alerts", [])),
            "source_fingerprints": dict(raw.get("source_fingerprints", {})),
        }

    for key, value in default.items():
        raw.setdefault(key, value)

    raw["events"] = [
        event
        for event in raw.get("events", [])
        if event.get("id") not in INVALIDATED_EVENT_IDS
    ]
    return raw


def save_state(state: dict) -> None:
    state["version"] = 2
    state["events"] = state.get("events", [])[-MAX_EVENTS:]
    state["seen_signal_fingerprints"] = state.get("seen_signal_fingerprints", [])[-MAX_SOURCE_FINGERPRINTS:]
    source_fp = state.get("source_fingerprints", {})
    if len(source_fp) > MAX_SOURCE_FINGERPRINTS:
        source_fp = dict(list(source_fp.items())[-MAX_SOURCE_FINGERPRINTS:])
    state["source_fingerprints"] = source_fp
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def normalized_source(signal: Signal, assessment: Assessment) -> dict:
    return {
        "signal_id": signal.id,
        "source_kind": signal.source_kind,
        "source_name": signal.source_name,
        "url": signal.url,
        "created_at": signal.created_at,
        "title": signal.title[:160],
        "status": assessment.status,
        "confidence": assessment.confidence,
        "evidence": signal.text[:700],
    }


def event_anchor(signal: Signal, assessment: Assessment) -> datetime:
    return parse_dt(assessment.expected_at) or parse_dt(signal.created_at) or utc_now()


def compatible_scope(a: str, b: str) -> bool:
    globalish = {"global", "global_paid", "shared_codex_work"}
    return a == b or (a in globalish and b in globalish)


def find_matching_event(state: dict, signal: Signal, assessment: Assessment) -> dict | None:
    anchor = event_anchor(signal, assessment)
    for event in reversed(state.get("events", [])):
        if event.get("product", "codex") != signal.product or event.get("type") != assessment.type:
            continue
        if signal.product == "claude" or assessment.type in {"promotion", "limit_change"}:
            # A campaign or an incident can last days. Distinct announcements
            # may land minutes apart, so dates alone are not sufficient here.
            if any(
                src.get("signal_id") == signal.id
                or (signal.product == "claude" and src.get("url") == signal.url)
                for src in event.get("sources", [])
            ):
                return event
            if assessment.type != "automatic_reset":
                continue
        if not compatible_scope(event.get("scope", "unknown"), assessment.scope):
            continue

        event_anchor_value = event.get("anchor_at") or event.get("expected_at") or event.get("last_seen") or event.get("first_seen")
        event_dt = parse_dt(event_anchor_value)
        if not event_dt:
            continue

        if abs((anchor - event_dt).total_seconds()) <= 18 * 3600:
            return event
    return None


def new_event_id(signal: Signal, assessment: Assessment) -> str:
    anchor = event_anchor(signal, assessment)
    prefix = {"banked_reset": "BANKED", "automatic_reset": "RESET",
              "promotion": "PROMO", "limit_change": "LIMIT"}[assessment.type]
    if signal.product == "claude":
        prefix = f"CLAUDE-{prefix}"
    digest = sha(f"{signal.product}|{assessment.type}|{signal.id}|{anchor.isoformat()}")[:8].upper()
    return f"{prefix}-{anchor.strftime('%Y%m%d')}-{digest}"


def merge_signal_into_event(state: dict, signal: Signal, assessment: Assessment) -> tuple[dict, bool, bool]:
    event = find_matching_event(state, signal, assessment)
    created = event is None

    if event is None:
        event = {
            "id": new_event_id(signal, assessment),
            "product": signal.product,
            "type": assessment.type,
            "status": assessment.status,
            "scope": assessment.scope,
            "confidence": assessment.confidence,
            "first_seen": iso_now(),
            "last_seen": iso_now(),
            "expected_at": assessment.expected_at,
            "anchor_at": event_anchor(signal, assessment).isoformat(),
            "sources": [],
            "notified_statuses": [],
        }
        state.setdefault("events", []).append(event)

    old_status = event.get("status")
    event["last_seen"] = iso_now()
    event["confidence"] = max(int(event.get("confidence", 0)), assessment.confidence)
    if assessment.summary:
        event["summary"] = assessment.summary
    if assessment.expires_at:
        event["expected_at"] = assessment.expected_at
        event["expires_at"] = assessment.expires_at
    if assessment.status == "likely" and old_status == "likely" and assessment.expected_at:
        event["expected_at"] = assessment.expected_at
    if assessment.status == "confirmed" and signal.source_kind == "tracker":
        event["occurred_at"] = signal.created_at
    if assessment.status == "confirmed" and assessment.scope != "unknown":
        event["scope"] = assessment.scope
    if not event.get("expected_at") and assessment.expected_at:
        event["expected_at"] = assessment.expected_at
    if not event.get("anchor_at"):
        event["anchor_at"] = event_anchor(signal, assessment).isoformat()

    source = normalized_source(signal, assessment)
    event["sources"] = [s for s in event.get("sources", []) if s.get("signal_id") != signal.id]
    event["sources"].append(source)

    if event["type"] == "automatic_reset":
        rank = {"likely": 1, "confirmed": 2}
        if rank.get(assessment.status or "", 0) > rank.get(old_status or "", 0):
            event["status"] = assessment.status
    elif event["type"] == "banked_reset":
        event["status"] = "banked"

    upgraded = old_status == "likely" and event.get("status") == "confirmed"
    return event, created, upgraded


def webhook_base(url: str) -> str:
    parts = urlsplit(url)
    return urlunsplit((parts.scheme, parts.netloc, parts.path, "", ""))


def send_discord(payload: dict) -> dict | None:
    if not DISCORD_WEBHOOK_URL:
        raise RuntimeError("DISCORD_WEBHOOK_URL secret is missing")
    try:
        response = requests.post(
            webhook_base(DISCORD_WEBHOOK_URL),
            params={"wait": "true"},
            json=payload,
            timeout=20,
        )
        response.raise_for_status()
    except requests.RequestException as exc:
        # Requests exceptions can include the full webhook URL.
        raise RuntimeError(f"Discord delivery failed ({type(exc).__name__})") from None
    try:
        return response.json()
    except Exception:
        return None


def record_source_health(state: dict, source_name: str, ok: bool, error: str | None = None) -> tuple[bool, bool]:
    health = state.setdefault("health", {}).setdefault(source_name, {
        "consecutive_failures": 0,
        "last_success": None,
        "last_failure": None,
        "first_failure_at": None,
        "last_error": None,
        "degraded_alert_sent": False,
    })
    health.setdefault("first_failure_at", None)

    was_degraded = bool(health.get("degraded_alert_sent"))
    now = iso_now()

    if ok:
        health["consecutive_failures"] = 0
        health["last_success"] = now
        health["last_error"] = None
        health["first_failure_at"] = None
        health["degraded_alert_sent"] = False
        return False, was_degraded

    health["consecutive_failures"] = int(health.get("consecutive_failures", 0)) + 1
    health["last_failure"] = now
    health["last_error"] = error or "unknown error"
    if not health.get("first_failure_at"):
        health["first_failure_at"] = now

    first_failure = parse_dt(health.get("first_failure_at"))
    stale_minutes = (
        (utc_now() - first_failure).total_seconds() / 60
        if first_failure else 0
    )
    should_alert = (
        (
            health["consecutive_failures"] >= HEALTH_FAILURE_THRESHOLD
            or stale_minutes >= HEALTH_STALE_MINUTES
        )
        and not health.get("degraded_alert_sent")
    )
    if should_alert:
        health["degraded_alert_sent"] = True
    return should_alert, False


SOURCE_FETCHERS = {
    "claude_status": fetch_incidents,
    "claude_changelog": fetch_changelog,
    "claude_help": fetch_offers,
    "openai_help": fetch_help,
    "openai_community": fetch_community,
    "codexreset": fetch_codexreset,
    "willcodexresets": fetch_willcodexresets,
}


def signal_fingerprint(signal: Signal, assessment: Assessment) -> str:
    if assessment.expires_at:
        return sha(f"{signal.id}|{assessment.type}|{assessment.expires_at}|{signal.text}")
    if signal.product == "claude" or signal.source_kind == "tracker_secondary":
        return sha(f"{signal.id}|{assessment.type}|{assessment.status}|{signal.text}")
    normalized = re.sub(r"\W+", " ", signal.text.lower())[:1400]
    return sha(f"{assessment.type}|{assessment.status}|{signal.source_kind}|{signal.url}|{normalized}")


def should_notify(event: dict) -> bool:
    return event.get("status") not in set(event.get("notified_statuses", []))


def mark_notified(event: dict) -> None:
    statuses = event.setdefault("notified_statuses", [])
    if event.get("status") not in statuses:
        statuses.append(event["status"])


def new_signals(state: dict, signals: list[Signal], seen: dict) -> Iterator[tuple[Signal, Assessment]]:
    fingerprints = state.setdefault("source_fingerprints", {})
    for signal in signals:
        fingerprints[signal.id] = sha(signal.text)
        for assessment in assess_benefits(signal):
            if not assessment.status or not assessment.type:
                continue
            fp = signal_fingerprint(signal, assessment)
            if fp not in seen:
                seen[fp] = None
                yield signal, assessment


def collect(state: dict) -> tuple[list[tuple[str, bool]], list[tuple[dict, Signal, Assessment, bool]]]:
    """Collect and merge a full round before choosing one notification per event."""
    initialized = state.get("initialized", False)
    health_notifications = []
    seen = dict.fromkeys(state.get("seen_signal_fingerprints", []))
    pending = {}

    baseline_events = set()
    for name, fetcher in SOURCE_FETCHERS.items():
        # A failing new source must still get its silent baseline on first success.
        first_success = not state.get("health", {}).get(name, {}).get("last_success")
        baseline = not initialized or (name.startswith("claude_") and first_success)
        try:
            signals = fetcher()
        except Exception as exc:
            alert, _ = record_source_health(state, name, False, str(exc))
            print(f"{name} failed: {exc}", file=sys.stderr)
            if alert:
                health_notifications.append((name, False))
            continue

        _, recovered = record_source_health(state, name, True)
        if recovered:
            health_notifications.append((name, True))
        print(f"{name}: {len(signals)} signal(s)")

        for signal, assessment in new_signals(state, signals, seen):
            event, created, upgraded = merge_signal_into_event(state, signal, assessment)
            if baseline and created:
                baseline_events.add(event["id"])
            expires = parse_dt(event.get("expected_at") if event["status"] == "likely" else event.get("expires_at"))
            historical = not initialized or (baseline and event["id"] in baseline_events)
            if historical:
                mark_notified(event)
                continue
            if expires and expires <= utc_now():
                pending.pop(event["id"], None)
                continue
            if not should_notify(event) or event["status"] != assessment.status:
                continue

            previous = pending.get(event["id"])
            if not previous or upgraded or signal.source_kind == "tracker":
                update = "likely" in event["notified_statuses"] and event["status"] == "confirmed"
                pending[event["id"]] = (event, signal, assessment, update)

    state["initialized"] = True
    state["seen_signal_fingerprints"] = list(seen)
    return health_notifications, list(pending.values())


def main() -> int:
    if TEST_DISCORD:
        send_discord(discord_test_payload())
        print("Discord test sent successfully")
        return 0

    state = load_state()
    existing_ids = {event["id"] for event in state["events"]}
    health_notifications, events = collect(state)
    for name, recovered in health_notifications:
        send_discord(discord_health_payload(name, state["health"][name], recovered=recovered))

    for event, signal, assessment, upgraded in events:
        send_discord(discord_event_payload(event, signal, assessment, upgraded=upgraded))
        mark_notified(event)
        print(f"Sent {event['status']} alert for {event['id']} from {signal.source_name}")

    announced = {event["id"] for event, *_ in events}
    now = utc_now()
    for event in state["events"]:
        reminder = reminder_window(event, now)
        if reminder and event["id"] in existing_ids:
            key, deadline = reminder
            if event["id"] not in announced:
                send_discord(discord_reminder_payload(event, deadline))
            event["last_reminder"] = key
        elif reminder and event["id"] in announced:
            # The new announcement already contains the imminent deadline.
            event["last_reminder"] = reminder[0]

    save_state(state)
    print(f"events={len(state['events'])}; notifications={len(events)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
