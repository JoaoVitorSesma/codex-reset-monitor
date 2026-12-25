#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
version="${1:-3.12}"
venv="${2:-.venv}"
interpreter="${PYTHON_BIN:-python$version}"

if [[ ! -f "$venv/pyvenv.cfg" ]]; then
  "$interpreter" -m venv "$venv"
fi
python="$venv/bin/python"
if [[ -f "$venv/Scripts/python.exe" ]]; then
  python="$venv/Scripts/python.exe"
fi

# Confira o ambiente efetivo antes de instalar pacotes, inclusive ao reutilizá-lo.
"$python" - "$version" <<'PY'
import sys

expected = sys.argv[1]
actual = f"{sys.version_info.major}.{sys.version_info.minor}"
print(f"Python {sys.version.split()[0]} no ambiente virtual")
if sys.prefix == sys.base_prefix or actual != expected:
    sys.exit(f"Esperado um ambiente virtual com Python {expected}. Escolha outro diretório.")
PY
"$python" -m pip install -r requirements.txt
"$python" -m pip check
