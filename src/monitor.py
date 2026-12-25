"""Orchestrate collection and deliver the notifications for a full round."""
from __future__ import annotations

import os
import re
import sys
from typing import Iterator

from agenda import reminder_window
from classification import assess_benefits
from common import Assessment, Signal, iso_now, parse_dt, sha, utc_now
from discord import send_discord
from events import merge_signal_into_event
from notifications import discord_event_payload, discord_health_payload, discord_reminder_payload, discord_test_payload
from sources.claude import fetch_changelog, fetch_incidents, fetch_offers
from sources.codex import fetch_community, fetch_help, fetch_resetnote, fetch_willcodexresets
from sources.http import source_error
from state_store import load_state, save_state


HEALTH_FAILURE_THRESHOLD = 3
HEALTH_STALE_MINUTES = 45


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
    health["last_error"] = error or "erro desconhecido"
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
    "willcodexresets": fetch_willcodexresets,
    "resetnote": fetch_resetnote,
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
    event.pop("pending_source_id", None)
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


def expired(event: dict) -> bool:
    deadline = parse_dt(event.get("expected_at") if event["status"] == "likely" else event.get("expires_at"))
    return bool(deadline and deadline <= utc_now())


def collect(state: dict) -> tuple[list[tuple[str, bool]], list[tuple[dict, Signal, Assessment, bool]]]:
    """Consulta as fontes e consolida a rodada em memória antes da entrega.

    Altera o estado recebido, inclusive o histórico de sinais já vistos. Retorna
    os avisos de saúde (fonte, recuperada) e os eventos pendentes (evento, sinal,
    avaliação, promoção de previsão). Quem chama decide se envia e salva a rodada.
    """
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
            reason = source_error(exc)
            alert, _ = record_source_health(state, name, False, reason)
            print(f"{name} indisponível: {reason}", file=sys.stderr)
            if alert:
                health_notifications.append((name, False))
            continue

        _, recovered = record_source_health(state, name, True)
        if recovered:
            health_notifications.append((name, True))
        print(f"{name}: {len(signals)} sinal(is)")

        for signal, assessment in new_signals(state, signals, seen):
            event, created, upgraded = merge_signal_into_event(state, signal, assessment)
            if baseline and created:
                baseline_events.add(event["id"])
            historical = not initialized or (baseline and event["id"] in baseline_events)
            # A importação do RSS também pode completar eventos que já existiam.
            # Preserve avisos da rodada e entregas interrompidas de outras fontes.
            queued = event["id"] in pending or event.get("pending_source_id")
            if historical or (name == "resetnote" and first_success and not queued):
                mark_notified(event)
                continue
            if expired(event):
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


def pending_deliveries(
    state: dict, announcements: list[tuple[dict, Signal, Assessment, bool]],
) -> list[tuple[dict, Signal, Assessment | None, bool]]:
    """Recupera avisos interrompidos usando só a fonte pública já salva no evento.

    A coleta atual tem prioridade, inclusive quando uma confirmação substitui
    uma previsão pendente. Eventos antigos sem marcador não entram na fila.
    """
    for event, signal, *_ in announcements:
        event["pending_source_id"] = signal.id
    current = {event["id"] for event, *_ in announcements}
    retries: list[tuple[dict, Signal, Assessment | None, bool]] = []
    for event in state["events"]:
        source_id = event.get("pending_source_id")
        if not source_id or event["id"] in current:
            continue
        if not should_notify(event) or expired(event):
            event.pop("pending_source_id", None)
            continue
        source = next((s for s in event.get("sources", []) if s.get("signal_id") == source_id), None)
        if source is None:
            print("Aviso pendente sem fonte correspondente no histórico.", file=sys.stderr)
            continue
        signal = Signal(
            id=source_id, source_kind=source["source_kind"], source_name=source["source_name"],
            title=source["title"], text="", url=source["url"], created_at=source["created_at"],
        )
        upgraded = event["status"] == "confirmed" and "likely" in event.get("notified_statuses", [])
        retries.append((event, signal, None, upgraded))
    return retries + announcements


def main() -> int:
    if os.environ.get("TEST_DISCORD", "false").lower() == "true":
        send_discord(discord_test_payload())
        print("Teste enviado ao Discord")
        return 0

    state = load_state()
    existing_ids = {event["id"] for event in state["events"]}
    health_notifications, announcements = collect(state)
    events = pending_deliveries(state, announcements)
    # A coleta antecipa as transições de saúde. Restaure os marcadores até
    # cada entrega, para que salvar o primeiro aviso não confirme os demais.
    for name, recovered in health_notifications:
        state["health"][name]["degraded_alert_sent"] = recovered
    for name, recovered in health_notifications:
        send_discord(discord_health_payload(name, state["health"][name], recovered=recovered))
        state["health"][name]["degraded_alert_sent"] = not recovered
        save_state(state)

    now = utc_now()
    for event, signal, assessment, upgraded in events:
        send_discord(discord_event_payload(event, signal, assessment, upgraded=upgraded))
        mark_notified(event)
        # O anúncio já cobre um lembrete que venceria nesta mesma rodada.
        if reminder := reminder_window(event, now):
            event["last_reminder"] = reminder[0]
        save_state(state)
        print(f"Aviso {event['status']} enviado para {event['id']} · {signal.source_name}")

    for event in state["events"]:
        reminder = reminder_window(event, now)
        if reminder and event["id"] in existing_ids:
            key, deadline = reminder
            send_discord(discord_reminder_payload(event, deadline))
            event["last_reminder"] = key
            save_state(state)

    save_state(state)
    print(f"Eventos: {len(state['events'])} · Avisos: {len(events)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
