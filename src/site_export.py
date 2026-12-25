"""Gera o site estático a partir do estado público e de recursos conhecidos."""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory

from agenda import write_calendar
from personal import render_dashboard
from viewer import public_agenda, write_viewer

OUTPUTS = {"index.html", "historico.html", "agenda.json", "agenda.ics", "_headers"}
HEADERS = """/*
  Content-Security-Policy: frame-ancestors 'none'
  Referrer-Policy: no-referrer
  X-Content-Type-Options: nosniff
  X-Frame-Options: DENY
"""


class SiteExportError(ValueError):
    """Orientação pública sem incorporar caminhos ou dados das entradas."""


def _check_target(target: Path) -> None:
    for folder in (target.parent, target):
        if folder.is_symlink() or folder.is_junction():
            raise SiteExportError("O destino do site não pode ser um link.")
    if target.exists() and any(
        item.name not in OUTPUTS or item.is_symlink() or not item.is_file() for item in target.iterdir()
    ):
        raise SiteExportError("Há arquivos inesperados em build/site. Preserve-os fora da pasta antes de gerar o site.")


def write_site(state: dict, now: datetime) -> Path:
    """Prepara a saída completa antes de trocar a versão anterior."""
    target = Path("build/site")
    _check_target(target)
    target.parent.mkdir(exist_ok=True)
    agenda = public_agenda(state, now)
    with TemporaryDirectory(dir=target.parent, prefix=".site-") as temporary:
        stage = Path(temporary) / "next"
        stage.mkdir()
        (stage / "index.html").write_text(render_dashboard(agenda, now), encoding="utf-8")
        write_viewer(state, stage / "historico.html")
        write_calendar(agenda["dates"], stage / "agenda.ics")
        (stage / "agenda.json").write_text(json.dumps(agenda), encoding="utf-8")
        (stage / "_headers").write_text(HEADERS, encoding="utf-8")
        _check_target(stage)
        if {p.name for p in stage.iterdir()} != OUTPUTS:
            raise SiteExportError("Pacote incompleto. A versão anterior foi preservada.")

        _check_target(target)
        # Fora do temporário até concluir a troca. Uma segunda falha na restauração
        # não pode apagar a última cópia publicável durante a limpeza automática.
        previous = target.with_name(".site-anterior")
        if previous.exists() or previous.is_symlink():
            raise SiteExportError("Confira build/.site-anterior antes de repetir a geração.")
        if target.exists():
            target.rename(previous)
        try:
            stage.rename(target)
        except OSError:
            if previous.exists():
                previous.rename(target)
            raise
        if previous.exists():
            previous.rename(Path(temporary) / "previous")
    return target / "index.html"
