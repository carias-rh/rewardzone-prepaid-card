"""Persist processed email state for resume support."""

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from .config import PROCESSED_STATE_FILE


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class StateStore:
    def __init__(self, path: Path | None = None):
        self.path = path or PROCESSED_STATE_FILE
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, Any] = self._load()

    def _load(self) -> dict[str, Any]:
        if not self.path.exists():
            return {}
        try:
            with open(self.path, encoding="utf-8") as f:
                return json.load(f)
        except (json.JSONDecodeError, OSError):
            return {}

    def save(self) -> None:
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(self._data, f, indent=2)

    def is_done(self, message_id: str) -> bool:
        entry = self._data.get(message_id)
        return entry is not None and entry.get("status") == "done"

    def is_token_done(self, token_id: str) -> bool:
        """Return True if any entry with this token_id is marked done."""
        token_id = token_id.upper()
        for entry in self._data.values():
            if entry.get("status") == "done":
                if entry.get("token_id", "").upper() == token_id:
                    return True
                url = entry.get("vault_url", "")
                if token_id in url.upper():
                    return True
        return False

    def mark_done(self, message_id: str, vault_url: str = "", token_id: str = "") -> None:
        self._data[message_id] = {
            "status": "done",
            "at": _now_iso(),
            "vault_url": _truncate_url(vault_url),
            "token_id": token_id,
        }
        self.save()

    def mark_done_by_token(self, vault_url: str) -> str:
        """Mark a token URL as done, synthesising a key if no email entry exists.

        Returns the key used.
        """
        token_id = _token_id_from_url(vault_url)
        # Reuse an existing entry for the same token if one exists
        for key, entry in self._data.items():
            stored = entry.get("token_id", "").upper() or entry.get("vault_url", "").upper()
            if token_id.upper() in stored:
                self._data[key] = {
                    "status": "done",
                    "at": _now_iso(),
                    "vault_url": _truncate_url(vault_url),
                    "token_id": token_id,
                }
                self.save()
                return key
        # No existing entry — create one keyed by token ID
        key = f"<manual:{token_id}>"
        self._data[key] = {
            "status": "done",
            "at": _now_iso(),
            "vault_url": _truncate_url(vault_url),
            "token_id": token_id,
        }
        self.save()
        return key

    def mark_failed(self, message_id: str, error: str, vault_url: str = "") -> None:
        self._data[message_id] = {
            "status": "failed",
            "at": _now_iso(),
            "error": error,
            "vault_url": _truncate_url(vault_url),
        }
        self.save()

    def list_all(self) -> list[dict]:
        rows = []
        for key, entry in self._data.items():
            rows.append({"key": key, **entry})
        return rows


def _truncate_url(url: str) -> str:
    if not url:
        return ""
    if "/token/" in url:
        parts = url.rstrip("/").split("/token/")
        if len(parts) == 2:
            tid = parts[1][:8] + "..." if len(parts[1]) > 8 else parts[1]
            return f"{parts[0]}/token/{tid}"
    return url[:80] + "..." if len(url) > 80 else url


def _token_id_from_url(url: str) -> str:
    if "/token/" in url:
        return url.rstrip("/").split("/token/")[-1].split("?")[0].upper()
    return url
