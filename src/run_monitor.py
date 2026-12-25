"""Interface de linha de comando do Reset Monitor."""
import argparse
from pathlib import Path

from agenda import public_dates, write_calendar
from common import utc_now
from state_store import load_state
from viewer import export_local


def main() -> int:
    parser = argparse.ArgumentParser(description="Reset Monitor · Anúncios do Codex e do Claude")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--viewer", action="store_true", help="gerar histórico HTML e agenda local sem enviar avisos")
    mode.add_argument("--personal", action="store_true", help="ler métricas locais e gerar o painel privado")
    mode.add_argument("--site", action="store_true", help="gerar site estático sem dados pessoais em build/site")
    mode.add_argument("--calendar", action="store_true", help="exportar apenas a agenda pública para state/agenda.ics")
    parser.add_argument("--refresh", action="store_true", help="consultar fontes públicas ao gerar histórico ou painel")
    args = parser.parse_args()
    if args.refresh and not (args.viewer or args.personal):
        parser.error("--refresh requer --viewer ou --personal")

    if args.site:
        from site_export import SiteExportError, write_site

        try:
            path = write_site(load_state(), utc_now())
        except SiteExportError as error:
            parser.error(str(error))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            parser.error("Não foi possível gerar o site. Confira o estado público e a pasta de saída.")
        print(path.resolve())
        return 0

    if args.calendar:
        dates = public_dates(load_state()["events"], utc_now())
        print(write_calendar(dates, Path("state/agenda.ics")).resolve())
        return 0

    if args.viewer or args.personal:
        state = load_state()
        if args.refresh:
            from monitor import collect

            collect(state)
        now = utc_now()
        path, agenda = export_local(state, now, reuse_latest=args.personal and not args.refresh)
        if args.personal:
            from personal import write_dashboard
            path = write_dashboard(agenda, now)
        print(path.resolve())
        return 0

    from monitor import main as run

    return run()


if __name__ == "__main__":
    raise SystemExit(main())
