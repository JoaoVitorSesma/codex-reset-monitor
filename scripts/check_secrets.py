"""Verifica somente o índice do Git, sem imprimir nomes, conteúdo ou erros do repositório."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PRIVATE_DIRS = {b"build", b".wrangler", b".venv", b"venv"}
TEMPLATES = {b".env.example", b".env.sample", b".dev.vars.example", b".dev.vars.sample"}
SECRET_PATTERN = (
    r"https://(discord\.com|discordapp\.com)/api/(v[0-9]+/)?webhooks/[0-9]+/[A-Za-z0-9._-]{20,}"
    r"|github_pat_[A-Za-z0-9_]{20,}|gh[pousr]_[A-Za-z0-9]{20,}|sk-[A-Za-z0-9_-]{20,}"
    r"|AKIA[0-9A-Z]{16}|xox[baprs]-[A-Za-z0-9-]{20,}|AIza[0-9A-Za-z_-]{35}"
    r'|"format"[[:space:]]*:[[:space:]]*"reset-monitor:(manual|usage)"'
)


def is_private(path: bytes) -> bool:
    """O Git separa diretórios com barra mesmo no Windows."""
    *folders, name = path.lower().split(b"/")
    if PRIVATE_DIRS.intersection(folders) or (b".claude" in folders and name == b"settings.local.json"):
        return True
    if name in TEMPLATES:
        return False
    return (
        name in {b".env", b".dev.vars"}
        or name.startswith((b".env.", b".dev.vars."))
        or (name.startswith((b"reset-monitor-anotacoes-", b"reset-monitor-uso-")) and name.endswith(b".json"))
        or name.endswith((b".pem", b".key", b".p12", b".pfx"))
    )


def main(root: Path = ROOT) -> int:
    """Retorna 1 para conteúdo bloqueado e 2 se não foi possível concluir a verificação."""
    try:
        listing = subprocess.run(
            ["git", "ls-files", "--cached", "-z"], cwd=root, capture_output=True, check=False
        )
        if listing.returncode or listing.stderr:
            raise OSError
        if any(is_private(path) for path in listing.stdout.split(b"\0")):
            print("Arquivo de uso local no índice. Confira os arquivos preparados.", file=sys.stderr)
            return 1

        result = subprocess.run(
            ["git", "grep", "--cached", "-a", "-q", "-E", "-e", SECRET_PATTERN, "--"],
            cwd=root, capture_output=True, check=False,
        )
        if result.returncode == 0:
            print("Possível credencial ou cópia privada no índice. Remova o conteúdo e revogue credenciais expostas.", file=sys.stderr)
            return 1
        if result.returncode != 1 or result.stderr:
            raise OSError
    except OSError:
        print("Falha ao verificar o índice do Git. Confira o repositório e repita.", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
