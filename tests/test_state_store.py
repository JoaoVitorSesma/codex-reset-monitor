import json
from pathlib import Path

import pytest

import state_store


def test_interrupted_state_replacement_keeps_previous_file(tmp_path, monkeypatch):
    path = tmp_path / "alerts.json"
    monkeypatch.setattr(state_store, "STATE_PATH", path)
    state_store.save_state({"initialized": True, "events": [{"id": "anterior"}]})
    before = path.read_bytes()

    def replacement_failed(self, target):
        assert target == path
        assert json.loads(self.read_text(encoding="utf-8"))["events"] == [{"id": "novo"}]
        raise OSError("arquivo em uso")

    with monkeypatch.context() as patch:
        patch.setattr(Path, "replace", replacement_failed)
        with pytest.raises(OSError, match="arquivo em uso"):
            state_store.save_state({"initialized": True, "events": [{"id": "novo"}]})

    assert path.read_bytes() == before
    assert list(tmp_path.iterdir()) == [path]
    state_store.save_state({"initialized": True, "events": [{"id": "novo"}]})
    assert state_store.load_state()["events"] == [{"id": "novo"}]
