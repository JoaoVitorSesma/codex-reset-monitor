"""Executa as verificações usadas no GitHub Actions, no Cloud e localmente."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    commands = (
        (sys.executable, "-m", "pytest", "-q"),
        ("node", "--check", "cloudflare/worker.js"),
        ("node", "--test", "cloudflare/**/*.test.js", "tests/**/*.test.mjs"),
        ("git", "diff", "--check"),
        ("git", "diff", "--cached", "--check"),
    )
    for command in commands:
        try:
            result = subprocess.run(command, cwd=ROOT, check=False)
        except FileNotFoundError:
            print(f"Comando indisponível: {command[0]}", file=sys.stderr)
            return 1
        if result.returncode:
            return result.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
