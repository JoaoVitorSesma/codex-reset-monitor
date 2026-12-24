"""Confere as referências das Actions sem depender da rede."""
import re
from pathlib import Path

WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def test_external_actions_use_full_commit_ids():
    calls = 0
    for workflow in WORKFLOWS.glob("*.y*ml"):
        for number, line in enumerate(workflow.read_text(encoding="utf-8").splitlines(), 1):
            match = re.match(r"^\s*(?:-\s*)?uses:\s*(.*)$", line)
            if not match:
                continue
            ref = match[1].split("#", 1)[0].strip().strip("\"'")
            if ref.startswith("./"):
                continue
            calls += 1
            assert re.fullmatch(r"[^@\s]+@[0-9a-f]{40}", ref), f"{workflow.name}:{number}"
    assert calls > 0
