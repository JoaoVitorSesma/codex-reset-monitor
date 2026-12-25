"""Read and persist the public state and its legacy migrations."""
from __future__ import annotations

import json
from pathlib import Path
from tempfile import NamedTemporaryFile


STATE_PATH = Path("state/alerts.json")

# Estes falsos positivos anteriores às regras atuais poderiam absorver um
# anúncio real e impedir o aviso por já constarem como notificados.
INVALIDATED_EVENT_IDS = {
    "BANKED-20260924-FBE5313D",
    "BANKED-20260925-1075C70B",
    "RESET-20260924-D029DD5B",
    "RESET-20260923-3F5BF311",
    "RESET-20260927-25183CE0",
}
MAX_EVENTS = 250
MAX_SOURCE_FINGERPRINTS = 1000


def load_state() -> dict:
    """Carrega o estado v2 e prepara uma primeira coleta silenciosa para o legado.

    Um arquivo ausente inicia um histórico vazio. Erros de leitura ou de JSON
    interrompem a execução para preservar o histórico existente.
    """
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

    raw = json.loads(STATE_PATH.read_text(encoding="utf-8"))

    if raw.get("version") != 2:
        return {
            **default,
            "initialized": False,
            "seen_signal_fingerprints": list(raw.get("seen_alerts", [])),
            "source_fingerprints": dict(raw.get("source_fingerprints", {})),
        }

    for key, value in default.items():
        raw.setdefault(key, value)

    # O coletor antigo foi retirado. Seus eventos e evidências seguem no histórico.
    raw["health"].pop("codexreset", None)
    raw["events"] = [
        event
        for event in raw.get("events", [])
        if event.get("id") not in INVALIDATED_EVENT_IDS
    ]
    return raw


def save_state(state: dict) -> None:
    """Aplica a retenção no próprio dicionário e substitui o arquivo local.

    Se a substituição falhar, o arquivo anterior permanece e o erro se propaga.
    A publicação no Git ocorre em outra etapa do workflow.
    """
    state["version"] = 2
    state["events"] = state.get("events", [])[-MAX_EVENTS:]
    state["seen_signal_fingerprints"] = state.get("seen_signal_fingerprints", [])[-MAX_SOURCE_FINGERPRINTS:]
    source_fp = state.get("source_fingerprints", {})
    if len(source_fp) > MAX_SOURCE_FINGERPRINTS:
        source_fp = dict(list(source_fp.items())[-MAX_SOURCE_FINGERPRINTS:])
    state["source_fingerprints"] = source_fp
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    contents = json.dumps(state, ensure_ascii=False, indent=2) + "\n"
    temporary_path = None
    try:
        with NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=STATE_PATH.parent,
            prefix=f".{STATE_PATH.name}.", suffix=".tmp", delete=False,
        ) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(contents)
        temporary_path.replace(STATE_PATH)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)
