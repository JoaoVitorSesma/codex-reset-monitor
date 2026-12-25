"""Gera uma amostra pública determinística para comparar versões do Python."""
import hashlib
import sys
from contextlib import chdir
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

NOW = datetime.fromisoformat("2026-12-24T01:00:00+00:00")


def export_sample(directory: Path) -> list[Path]:
    """Usa somente eventos fictícios e mantém a saída fora do painel local."""
    from viewer import export_local

    state = {
        "version": 2,
        "health": {"openai_help": {"last_success": NOW.isoformat()}},
        "events": [
            {"id": "legado", "status": "confirmed", "occurred_at": "2026-12-23T13:00:00-03:00"},
            {"id": "previsao", "product": "codex", "status": "likely", "expected_at": "2026-12-24T02:00:00Z"},
            {"id": "resgate", "product": "claude", "status": "banked", "expires_at": "2026-12-25T07:59:00Z"},
            {"id": "oferta", "product": "claude", "status": "promotion", "expires_at": "2027-01-03T16:00:00-08:00"},
        ],
    }
    for event in state["events"]:
        event["first_seen"] = "2026-12-23T17:00:00Z"
    with chdir(directory):
        history, _ = export_local(state, NOW, reuse_latest=False)
        output = history.resolve().parent
        return [history.resolve(), output / "agenda.json", output / "agenda.ics"]


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
    with TemporaryDirectory() as temp:
        for path in export_sample(Path(temp)):
            # HTML pode ter finais de linha nativos. O iCalendar precisa preservar CRLF.
            data = path.read_bytes() if path.suffix == ".ics" else path.read_text(encoding="utf-8").encode()
            print(path.name, hashlib.sha256(data).hexdigest())
