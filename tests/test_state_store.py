import json
from pathlib import Path

from src.state_store import StateStore


def test_state_mark_done(tmp_path: Path):
    path = tmp_path / "processed.json"
    store = StateStore(path)
    store.mark_done("msg-1", "https://account.mypaymentvault.com/token/ABCD1234EF567890", "ABCD1234")
    assert store.is_done("msg-1")
    data = json.loads(path.read_text())
    assert data["msg-1"]["status"] == "done"
    assert "ABCD1234" in data["msg-1"]["vault_url"]
