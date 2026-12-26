"""One vocabulary for Discord, mobile previews and the history viewer."""
from __future__ import annotations

import re
from dataclasses import dataclass

from common import Assessment, Signal, display_brt, iso_now, parse_dt


@dataclass(frozen=True)
class Style:
    icon: str
    label: str
    color: int
    action: str


STYLES = {
    "confirmed": Style("✅", "Reset confirmado", 0x20B769, "Sem ação manual"),
    "likely": Style("⏳", "Reset previsto", 0xF2BD21, "Aguarde a confirmação"),
    "banked": Style("✋", "Resgate manual", 0x914DDE, "Confira em Configurações → Uso"),
    "promotion": Style("🎁", "Promoção de uso", 0xE8358D, "Confira o prazo e as condições"),
    "limit_change": Style("📊", "Mudança de limite", 0x397AF5, "Confira o limite do seu plano"),
}
PRODUCTS = {"codex": "Codex", "claude": "Claude"}
SCOPES = {
    "global": "Todos os usuários",
    "global_paid": "Planos pagos",
    "shared_codex_work": "Codex e ChatGPT Work",
    "affected": "Contas afetadas",
    "eligible": "Contas elegíveis",
}
SOURCE_NAMES = {
    "openai_help": "Ajuda da OpenAI",
    "openai_community": "Comunidade da OpenAI",
    "resetnote": "ResetNote",
    "willcodexresets": "willcodexresets.com",
    "claude_status": "Claude Status",
    "claude_changelog": "Claude Changelog",
    "claude_help": "Ofertas do Claude",
}
UNKNOWN_TIME = "Não informado pela fonte"


def audience(scope: str) -> str:
    if scope.startswith("plans:"):
        return ", ".join(plan.title() for plan in scope[6:].split(","))
    return SCOPES.get(scope, "Público não informado")


def rollout_in_progress(event: dict) -> bool:
    return event["status"] == "likely" and any(
        source.get("source_kind") == "resetnote"
        and source.get("title", "").lower().endswith("reset mostly rolled out")
        for source in event.get("sources", [])
    )


def explanation(event: dict) -> str:
    if rollout_in_progress(event):
        return "O reset já chegou à maioria das contas. Ainda não há confirmação de conclusão global."
    if event.get("summary"):
        return event["summary"]
    if event["status"] == "banked":
        if event.get("product") == "claude":
            return "Se a oferta aparecer no Claude, confira a validade e use “Reset for free” quando precisar."
        return "O crédito não é automático. Quando estiver disponível, resgate em Settings → Usage."
    return {
        "confirmed": "Os limites foram renovados automaticamente.",
        "likely": "A renovação automática foi anunciada. O saldo ainda pode estar igual.",
        "promotion": "A oferta pode variar conforme o plano.",
        "limit_change": "O anúncio altera os limites de uso.",
    }[event["status"]]


def has_forecast_deadline(event: dict) -> bool:
    expected = event.get("expected_at")
    return bool(expected) and any(src.get("expected_by") == expected for src in event.get("sources", []))


def event_time(event: dict) -> tuple[str, str]:
    expected = event.get("expected_at")
    status = event["status"]
    if status == "confirmed":
        actual = event.get("occurred_at") or next((
            src["created_at"] for src in event.get("sources", [])
            if src.get("source_kind") == "tracker" and src.get("created_at")
        ), None)
        if actual:
            return "Horário do reset", display_brt(actual)
        if has_forecast_deadline(event):
            return "Prazo anunciado para o reset", display_brt(expected)
        if expected:
            return "Horário anunciado do reset", display_brt(expected)
        return "Horário do reset", UNKNOWN_TIME
    if status == "likely" and has_forecast_deadline(event):
        return "Prazo previsto para o reset", display_brt(expected)
    if status == "promotion" and expected and event.get("expires_at"):
        return "Período da oferta", f"{display_brt(expected)} até {display_brt(event['expires_at'])}"
    if status == "banked" and event.get("expires_at"):
        return "Resgate até", display_brt(event["expires_at"])
    label = {
        "likely": "Horário previsto do reset",
        "banked": "Horário de disponibilidade",
        "promotion": "Início da oferta",
        "limit_change": "Início da mudança",
    }[status]
    return label, display_brt(expected) if expected else UNKNOWN_TIME


def _payload(content: str, description: str, color: int, fields: list[dict], **extra) -> dict:
    return {
        "username": "Reset Monitor",
        "allowed_mentions": {"parse": []},
        "content": content,
        "embeds": [{
            "description": description,
            "color": color,
            "fields": fields,
            "timestamp": iso_now(),
            **extra,
        }],
    }


def _field(name: str, value: str) -> dict:
    return {"name": name, "value": value, "inline": True}


def discord_event_payload(event: dict, signal: Signal, assessment: Assessment | None, upgraded: bool = False) -> dict:
    status = event["status"]
    style = STYLES[status]
    if rollout_in_progress(event):
        style = Style("⏳", "Reset em andamento", style.color, "Confira seu saldo")
    product = PRODUCTS[event.get("product", signal.product)]
    scope = audience(event.get("scope", "unknown"))
    # Keep the action in plain content so it survives clients that omit embeds.
    label = style.label
    if status in {"promotion", "limit_change"} and event.get("summary"):
        label = event["summary"].split(".")[0]
    headline = f"{style.icon} {product} · {label} · {style.action}"
    if event.get("scope", "unknown") != "unknown":
        headline += f" · {scope}"
    details = dict(event, product=event.get("product", signal.product),
                   expected_at=event.get("expected_at") or (assessment.expected_at if assessment else None))
    if status == "confirmed" and signal.source_kind == "tracker" and signal.created_at:
        details["occurred_at"] = signal.created_at
    time_label, when = event_time(details)
    description = explanation(details)
    if status == "likely" and (expected := parse_dt(details["expected_at"])):
        if has_forecast_deadline(details):
            description += f" O prazo previsto termina <t:{int(expected.timestamp())}:R>."
            headline += f" · Até {when}"
        else:
            description += f" Previsão <t:{int(expected.timestamp())}:R>."
            headline += f" · {when}"
    elif status in {"banked", "promotion"} and event.get("expires_at"):
        headline += f" · Até {display_brt(event['expires_at'])}"

    fields = [_field("Público", scope)]
    if status in {"confirmed", "likely", "banked"} or details["expected_at"]:
        fields.append(_field(time_label, when))
    fields.append(_field("Detectado pelo monitor", display_brt(event.get("first_seen"))))

    if upgraded:
        description = "Previsão anterior confirmada. " + description
    heading = f"{product} · {style.label}"
    if signal.source_kind.startswith("claude_") and status in {"promotion", "limit_change", "banked"}:
        # Do not forward raw body text, user mentions or Markdown links.
        title = re.sub(r"[][\\\x60*_~<>@|]", "", signal.title).strip()
        if title:
            heading = f"{product} · {title[:140]}"
    return _payload(
        headline, description, style.color, fields,
        title=heading, url=signal.url,
        footer={"text": f"Fonte · {signal.source_name}"[:200]},
    )


def discord_reminder_payload(event: dict, deadline: str) -> dict:
    status = event["status"]
    product = PRODUCTS[event.get("product", "codex")]
    style = STYLES[status]
    label, action = {
        "likely": ("Reset previsto", "Aproveite o saldo atual se precisar. Aguarde a confirmação antes de contar com a renovação."),
        "banked": ("Prazo de resgate", "Confira a validade em Configurações → Uso. Resgate se precisar de saldo antes da renovação normal."),
        "promotion": ("Fim da promoção", "Priorize as tarefas que aproveitam o benefício enquanto ele está ativo."),
    }[status]
    when = display_brt(deadline)
    if status == "likely" and has_forecast_deadline(event):
        label = "Prazo previsto para o reset"
        when = f"Até {when}"
    return _payload(
        f"{style.icon} {product} · {label} · {when} · {style.action}",
        f"{label} <t:{int(parse_dt(deadline).timestamp())}:R>. {action}",
        style.color, [_field("Público", audience(event.get("scope", "unknown")))],
    )


def discord_test_payload() -> dict:
    return _payload(
        "🧪 Reset Monitor · Teste do Discord",
        "O Discord recebeu o teste. Nenhum evento foi registrado ou alterado.",
        0x94A3B8, [], title="Teste de entrega · Codex e Claude",
    )


def discord_health_payload(source_name: str, health: dict, recovered: bool = False) -> dict:
    name = SOURCE_NAMES.get(source_name, source_name)
    if recovered:
        return _payload(
            f"📡 Monitor · Fonte recuperada · {name}",
            "A coleta voltou a funcionar. Nenhuma ação necessária.",
            0x14B8C8, [], title="Coleta restabelecida",
        )
    failures = health.get("consecutive_failures", 0)
    last = display_brt(health["last_success"]) if health.get("last_success") else "Sem coleta anterior"
    return _payload(
        f"⚠️ Monitor · Fonte indisponível · {name}",
        f"Avisos dessa fonte podem atrasar. Verifique a coleta de **{name}** no GitHub Actions.",
        0xE97924, [_field("Falhas seguidas", str(failures)), _field("Última coleta", last)],
        title="Cobertura parcial",
    )
