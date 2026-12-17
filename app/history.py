"""Persistent download history and duplicate-prevention registry."""

from __future__ import annotations

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_HISTORY_PATH = Path("data/history.json")


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


class HistoryStore:
    """Thread-safe local JSON store for download history and duplicate tracking."""

    def __init__(self, history_path: Path | str = DEFAULT_HISTORY_PATH) -> None:
        self.history_path = Path(history_path)
        self._lock = threading.Lock()
        self._entries: list[dict[str, Any]] = []
        self._completed_keys: set[str] = set()
        self._load_unlocked()

    def _load_unlocked(self) -> None:
        if not self.history_path.exists():
            return
        try:
            payload = json.loads(self.history_path.read_text(encoding="utf-8"))
            if isinstance(payload, dict):
                entries = payload.get("entries", [])
                if isinstance(entries, list):
                    self._entries = entries
                keys = payload.get("completed_keys", [])
                if isinstance(keys, list):
                    self._completed_keys = set(str(k) for k in keys)
        except (OSError, json.JSONDecodeError):
            self._entries = []
            self._completed_keys = set()

    def _save_unlocked(self) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "entries": self._entries,
            "completed_keys": sorted(self._completed_keys),
        }
        self.history_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")

    def is_duplicate(self, canonical_key: str) -> bool:
        """Return True if a canonical target key was previously downloaded."""
        with self._lock:
            return canonical_key in self._completed_keys

    def record_entry(
        self,
        *,
        job_id: str,
        raw_input: str,
        kind: str,
        identifier: str,
        canonical_key: str,
        canonical_url: str,
        status: str,
        items_downloaded: int = 0,
        output_path: str = "",
        error: str = "",
    ) -> dict[str, Any]:
        """Append a history entry and update duplicate registry on completion."""
        entry = {
            "id": uuid.uuid4().hex[:12],
            "job_id": job_id,
            "raw_input": raw_input,
            "kind": kind,
            "identifier": identifier,
            "canonical_key": canonical_key,
            "canonical_url": canonical_url,
            "status": status,
            "items_downloaded": items_downloaded,
            "output_path": output_path,
            "error": error,
            "timestamp": _utc_now_iso(),
        }
        with self._lock:
            self._entries.insert(0, entry)
            if status == "completed":
                self._completed_keys.add(canonical_key)
            self._save_unlocked()
        return entry

    def list_entries(
        self,
        *,
        status: str | None = None,
        kind: str | None = None,
        search: str | None = None,
        limit: int = 200,
    ) -> list[dict[str, Any]]:
        """Filter and return history entries (newest first)."""
        with self._lock:
            results = list(self._entries)

        if status:
            results = [e for e in results if e.get("status") == status]
        if kind:
            results = [e for e in results if e.get("kind") == kind]
        if search:
            q = search.strip().lower()
            results = [
                e
                for e in results
                if q in str(e.get("identifier", "")).lower()
                or q in str(e.get("raw_input", "")).lower()
                or q in str(e.get("output_path", "")).lower()
                or q in str(e.get("error", "")).lower()
            ]
        return results[: max(1, limit)]

    def get_stats(self) -> dict[str, Any]:
        """Compute aggregate download statistics for the dashboard."""
        with self._lock:
            entries = list(self._entries)
            unique_completed = len(self._completed_keys)

        completed = sum(1 for e in entries if e.get("status") == "completed")
        failed = sum(1 for e in entries if e.get("status") == "failed")
        skipped = sum(1 for e in entries if e.get("status") == "skipped_duplicate")
        media_items = sum(int(e.get("items_downloaded", 0) or 0) for e in entries)

        return {
            "total_records": len(entries),
            "completed_count": completed,
            "failed_count": failed,
            "skipped_duplicates_count": skipped,
            "total_media_items": media_items,
            "unique_targets_archived": unique_completed,
        }

    def clear(self) -> None:
        """Clear all stored history entries and duplicate tracking keys."""
        with self._lock:
            self._entries.clear()
            self._completed_keys.clear()
            self._save_unlocked()
