"""Match public announcements and update event history."""
from __future__ import annotations

from datetime import datetime

from common import Assessment, Signal, iso_now, parse_dt, sha, utc_now


def normalized_source(signal: Signal, assessment: Assessment) -> dict:
    source = {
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
    if signal.reset_post_id:
        source["reset_post_id"] = signal.reset_post_id
    if signal.expected_by:
        source["expected_by"] = signal.expected_by
    return source


def event_anchor(signal: Signal, assessment: Assessment) -> datetime:
    return parse_dt(assessment.expected_at) or parse_dt(signal.created_at) or utc_now()


def compatible_scope(a: str, b: str) -> bool:
    globalish = {"global", "global_paid", "shared_codex_work"}
    return a == b or (a in globalish and b in globalish)


def find_matching_event(state: dict, signal: Signal, assessment: Assessment) -> dict | None:
    anchor = event_anchor(signal, assessment)
    # O GUID do RSS já está no signal_id do estado v2, inclusive antes de
    # o outro rastreador informar o mesmo ID da publicação original.
    post_id = signal.reset_post_id
    if signal.source_kind == "resetnote":
        post_id = signal.id.removeprefix("resetnote-")

    if post_id:
        for event in reversed(state.get("events", [])):
            if event.get("product", "codex") != signal.product or event.get("type") != assessment.type:
                continue
            if any(
                src.get("signal_id") == f"resetnote-{post_id}" or src.get("reset_post_id") == post_id
                for src in event.get("sources", [])
            ):
                return event

    for event in reversed(state.get("events", [])):
        if event.get("product", "codex") != signal.product or event.get("type") != assessment.type:
            continue
        if post_id and any(
            src.get("source_kind") == "resetnote" or src.get("reset_post_id") for src in event.get("sources", [])
        ):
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
    """Atualiza o histórico em memória e devolve o evento e dois indicadores.

    O primeiro indica criação. O segundo indica que uma previsão existente
    foi confirmada. Um evento que já nasce confirmado só marca o primeiro.
    """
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
