#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "${BASH_SOURCE[0]}")/.."
python3.12 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
