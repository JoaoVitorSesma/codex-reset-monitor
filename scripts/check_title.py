"""Confere o cabeçalho de um commit ou PR sem imprimir o texto recebido."""

import re
import sys

TITLE = re.compile(
    r"(?:feat|fix|docs|refactor|perf|test|ci|build|chore|style|revert)"
    r"(?:\([^()\s]+\))?!?: \S[^\r\n]*"
)


def valid_title(title: str) -> bool:
    """Verifica a estrutura. O sentido da descrição cabe à revisão."""
    return TITLE.fullmatch(title) is not None


if __name__ == "__main__":
    if len(sys.argv) != 2 or not valid_title(sys.argv[1]):
        sys.exit(
            "Use tipo(escopo): descrição, como 'fix(agenda): evita lembrete duplicado'. Veja CONTRIBUTING.md."
        )
