"""Which division of a large company a posting belongs to (PLAN.md decision 38).

A company whose businesses work in different sectors lists `divisions` in companies.yml
(GE Vernova: Gas Power, Wind, Grid and more). Each of its postings is tagged with one:

  1. title  the division whose words come first in the title;
  2. text   else the one whose words come first in the posting text (its first TEXT_LIMIT
            characters, where postings say which business they are in);
  3. place  else the one that names the posting's first US site ("Greenville, SC");
  4. main   else the company's main division.

Words are plain phrases, matched whole and without regard to case. On a tie (two divisions'
words starting at the same place) the division listed first wins. The publish step and the
board then use the division's sectors, categories and tier instead of the whole company's.
"""
from __future__ import annotations

import re

TEXT_LIMIT = 4000


def _pattern(words: list[str]) -> re.Pattern | None:
    phrases = sorted({w.strip() for w in words if w.strip()}, key=len, reverse=True)
    if not phrases:
        return None
    alternatives = "|".join(re.escape(phrase) for phrase in phrases)
    return re.compile(r"(?<![A-Za-z0-9])(?:" + alternatives + r")(?![A-Za-z0-9])", re.IGNORECASE)


class Divisions:
    """One company's divisions, ready to tag its postings."""

    def __init__(self, divisions: list[dict]) -> None:
        self.main = next(d["id"] for d in divisions if d.get("main"))
        self.patterns = [(d["id"], p) for d in divisions for p in [_pattern(d.get("words") or [])] if p]
        self.places = {}
        for division in divisions:
            for place in division.get("places") or []:
                self.places.setdefault(place.lower(), division["id"])

    def _first(self, text: str) -> str | None:
        best: tuple[int, str] | None = None
        for division_id, pattern in self.patterns:
            found = pattern.search(text)
            if found and (best is None or found.start() < best[0]):
                best = (found.start(), division_id)
        return best[1] if best else None

    def assign(self, raw: dict) -> tuple[str, str]:
        """(division id, how it was decided: 'title', 'text', 'place' or 'main') for one raw posting."""
        found = self._first(raw.get("title") or "")
        if found:
            return found, "title"
        found = self._first((raw.get("description_text") or "")[:TEXT_LIMIT])
        if found:
            return found, "text"
        for location in raw.get("locations") or []:
            if location.get("city") and location.get("state"):
                found = self.places.get(f"{location['city']}, {location['state']}".lower())
                if found:
                    return found, "place"
        return self.main, "main"


def registry_divisions(registry_file: dict) -> dict[str, Divisions]:
    """Every company that lists divisions, by company id."""
    return {c["id"]: Divisions(c["divisions"]) for c in registry_file["companies"] if c.get("divisions")}
