"""Command line entry point. Viewer modes never post to Discord or save state."""
import argparse
from pathlib import Path

import monitor
from agenda import public_dates, write_calendar
from common import utc_now
from viewer import export_local


def main() -> int:
    parser = argparse.ArgumentParser(description="Monitor de anúncios do Codex e do Claude")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--viewer", action="store_true", help="gerar histórico HTML e agenda local sem enviar avisos")
    mode.add_argument("--personal", action="store_true", help="ler métricas locais e gerar o painel privado")
    mode.add_argument("--calendar", action="store_true", help="exportar apenas a agenda pública para state/agenda.ics")
    parser.add_argument("--refresh", action="store_true", help="consultar fontes públicas ao gerar histórico ou painel")
    args = parser.parse_args()
    if args.refresh and not (args.viewer or args.personal):
        parser.error("--refresh requer --viewer ou --personal")

    if args.calendar:
        dates = public_dates(monitor.load_state()["events"], utc_now())
        print(write_calendar(dates, Path("state/agenda.ics")).resolve())
        return 0

    if args.viewer or args.personal:
        state = monitor.load_state()
        if args.refresh:
            monitor.collect(state)
        now = utc_now()
        path, agenda = export_local(state, now, reuse_latest=args.personal and not args.refresh)
        if args.personal:
            from personal import write_dashboard
            path = write_dashboard(agenda, now)
        print(path.resolve())
        return 0
    return monitor.main()


if __name__ == "__main__":
    raise SystemExit(main())
