"""Posting details kept from earlier runs, so a posting's description is not asked again every day.

Most readers list a board in one or a few requests, then ask one request per posting
for its description (normalize.Details). Before 2026-12-01 every run asked them all
again: about 7,300 of a run's 8,600 requests, for postings it already had (110 were new
that day). The owner decided on 2026-12-01 (PLAN.md decision 33) that a posting's
details may be reused for up to REFRESH_DAYS days.

The rules:

  * the board's list is still read every run, so a posting leaves the board the day
    it leaves the list, and a new posting is asked for at once;
  * a kept answer is used while it is younger than REFRESH_DAYS. Each key also has
    its own day of the cycle (a hash of the key) on which it is asked again once it
    is a day old, so about 1/REFRESH_DAYS of the postings are refreshed each run
    instead of all of them on one day;
  * when a refresh fails, the kept answer is used, as the posting's last known
    details, rather than none;
  * only answers that came back whole are kept; a refusal is never kept;
  * an entry nobody asked for in FORGET_DAYS days is dropped (the posting left).

The file is data/state/details.json.gz (ignored by git). Values are kept as JSON
text, so a reader that changes what it was given cannot change what is kept.
"""
from __future__ import annotations

import gzip
import json
import threading
import zlib
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pipeline.io import ROOT

PATH = ROOT / "data" / "state" / "details.json.gz"
REFRESH_DAYS = 7
FORGET_DAYS = 14
MISSING = object()


def _iso(moment: datetime) -> str:
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def _parse(text: str) -> datetime:
    return datetime.fromisoformat(text.replace("Z", "+00:00"))


class DetailCache:
    """Kept detail answers, keyed by the address they were asked from. Thread-safe."""

    def __init__(self, entries: dict | None = None, path: Path | None = None,
                 now: datetime | None = None, refresh_days: int = REFRESH_DAYS) -> None:
        self.entries: dict[str, dict] = entries or {}
        self.path = path
        self.now = now or datetime.now(timezone.utc)
        self.refresh_days = refresh_days
        self._lock = threading.Lock()
        self.reused = 0
        self.asked = 0
        self.stale_used = 0

    @classmethod
    def load(cls, path: Path = PATH, **kwargs) -> "DetailCache":
        entries = {}
        if path.exists():
            try:
                with gzip.open(path, "rt", encoding="utf-8") as handle:
                    entries = json.load(handle).get("entries", {})
            except (OSError, ValueError, EOFError):
                entries = {}            # a damaged file costs one full run, nothing more
        return cls(entries, path=path, **kwargs)

    def due(self, key: str, entry: dict) -> bool:
        """True when the kept answer should be asked again this run."""
        age = self.now - _parse(entry["at"])
        if age >= timedelta(days=self.refresh_days):
            return True
        turn = (self.now.date().toordinal() + zlib.crc32(key.encode("utf-8"))) % self.refresh_days == 0
        return turn and age >= timedelta(days=1)

    def fresh(self, key: str) -> Any:
        """The kept answer when it may be used without asking, else MISSING."""
        with self._lock:
            entry = self.entries.get(key)
            if entry is None or self.due(key, entry):
                return MISSING
            entry["used"] = _iso(self.now)
            self.reused += 1
            return json.loads(entry["value"])

    def stale(self, key: str) -> Any:
        """The kept answer whatever its age (a refresh failed), else MISSING."""
        with self._lock:
            entry = self.entries.get(key)
            if entry is None:
                return MISSING
            entry["used"] = _iso(self.now)
            self.stale_used += 1
            return json.loads(entry["value"])

    def put(self, key: str, value: Any) -> None:
        stamp = _iso(self.now)
        text = json.dumps(value, ensure_ascii=False, separators=(",", ":"))
        with self._lock:
            self.entries[key] = {"at": stamp, "used": stamp, "value": text}
            self.asked += 1

    def forget_old(self) -> int:
        """Drop entries not used in FORGET_DAYS days; the number dropped."""
        limit = self.now - timedelta(days=FORGET_DAYS)
        with self._lock:
            old = [key for key, entry in self.entries.items() if _parse(entry["used"]) < limit]
            for key in old:
                del self.entries[key]
        return len(old)

    def save(self) -> None:
        if self.path is None:
            return
        self.forget_old()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_name(self.path.name + ".tmp")
        with self._lock:
            with gzip.open(temporary, "wt", encoding="utf-8") as handle:
                json.dump({"state_version": 0, "entries": self.entries}, handle, ensure_ascii=False,
                          separators=(",", ":"))
        temporary.replace(self.path)

    def summary(self) -> str:
        return (f"details: {self.reused} reused from earlier runs, {self.asked} asked"
                + (f", {self.stale_used} kept after a failed refresh" if self.stale_used else "")
                + f"; {len(self.entries)} kept")
