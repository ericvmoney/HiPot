"""Shared pieces the readers use to turn feed values into contract values.

A reader returns one *draft* per posting: a dict with the keys in DRAFT_KEYS.
`pipeline.collect.run.finish` turns a draft into a raw job (id, source, metros,
workplace, clipping, first and last seen).
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

import re
import time
from datetime import datetime, timezone
from typing import Any, Callable

from pipeline.collect.fetch import DEADLINE, Blocked, FetchError, is_timeout
from pipeline.collect.reuse import MISSING

TIMEOUT_STREAK = 3      # a board's detail requests stop after this many timeouts in a row
SLOW_WINDOW = (20, 5)   # ...or when 5 of the last 20 timed out or were slow
SLOW_ASK = DEADLINE / 2  # a detail request this slow (a retry included) counts as slow
DETAIL_BUDGET = 2 * 3600.0  # ...or after two hours of one board

DRAFT_KEYS = (
    "posting_id", "title", "url", "locations", "workplace", "employment",
    "pay", "posted_date", "department", "description_text",
)


@dataclass
class ReadResult:
    """What a reader found when a plain list of drafts does not say enough.

    status is a run status from schema/raw-jobs-file.schema.json ('ok',
    'none-open', 'partial', 'unreadable', 'no-careers-page', 'ats-found',
    'blocked', 'skipped'); note goes into the run entry's 'error' field.
    seen_at, when given, is when the drafts were really read (postings carried
    from an earlier read keep that time as their last_seen)."""
    drafts: list = field(default_factory=list)
    status: str = "ok"
    note: str | None = None
    seen_at: str | None = None


class Details:
    """A reader's per-posting detail requests, which stop asking when the host
    is too slow to finish the board. Three rules, whichever comes first:

      streak   TIMEOUT_STREAK timeouts in a row (a host holding its connections
               makes each request wait out the deadline);
      window   SLOW_WINDOW[1] of the last SLOW_WINDOW[0] requests timed out or
               took SLOW_ASK seconds or more. A host that misses the deadline on
               every other request, or answers just inside it, never makes three
               timeouts in a row: on 2026-11-28 GE Vernova's board held a run for
               31 hours that way;
      budget   DETAIL_BUDGET seconds since the first request. A board as large as
               GE Vernova's legitimately takes about 75 minutes.

        details = Details()
        for item in listed:
            info = details.ask(lambda: fetcher.get_json(...), default={})
            drafts.append(...)
        return details.result(drafts)

    `ask` returns `default` when the request fails or once the loop has
    stopped, so each posting is still kept from the board's list. A refusal
    (Blocked) still ends the company. `result` gives the drafts, or a partial
    ReadResult with the note when the loop stopped. A reader whose list itself
    is paged checks `out_of_time()` between pages."""

    def __init__(self, limit: int = TIMEOUT_STREAK, window: tuple[int, int] = None, slow: float = None,
                 budget: float = None, clock: Callable[[], float] = time.monotonic, reuse=None) -> None:
        # reuse: the run's DetailCache (pipeline/collect/reuse.py), or None to ask every time.
        # A reader passes getattr(fetcher, "reuse", None) and gives each ask its address as `key`.
        self.reuse = reuse
        self.limit = limit
        self.window = window or SLOW_WINDOW
        self.slow = SLOW_ASK if slow is None else slow
        self.budget = DETAIL_BUDGET if budget is None else budget
        self.clock = clock
        self.started = clock()
        self.recent: deque = deque(maxlen=self.window[0])
        self.streak = 0
        self.stopped = False
        self.why: str | None = None
        self.skipped = 0

    def out_of_time(self) -> bool:
        """True, and the loop stopped, once the board has had its time."""
        if self.clock() - self.started > self.budget:
            self._stop(f"stopped after {self.budget / 3600:g} hours, the time allowed for one board")
            return True
        return False

    def _stop(self, why: str) -> None:
        self.stopped = True
        self.why = self.why or why

    def ask(self, call: Callable[[], Any], default: Any = None, key: str | None = None) -> Any:
        """The answer of `call`, or `default` when it fails or the loop has stopped.

        With a `key` (the address asked) and a DetailCache, an answer kept from an
        earlier run is used instead of asking while it is fresh, and still used when
        asking again fails; an answer that comes back is kept for later runs."""
        reuse = self.reuse if key is not None else None
        if reuse is not None:
            kept = reuse.fresh(key)
            if kept is not MISSING:
                return kept
        if not self.stopped:
            self.out_of_time()
        if self.stopped:
            kept = reuse.stale(key) if reuse is not None else MISSING
            if kept is not MISSING:
                return kept
            self.skipped += 1
            return default
        began = self.clock()
        try:
            value = call()
        except Blocked:
            raise
        except FetchError as error:
            timed_out = is_timeout(error)
            self.streak = self.streak + 1 if timed_out else 0
            if self.streak >= self.limit:
                self._stop(f"stopped after {self.limit} timeouts in a row")
            self._count(timed_out or self.clock() - began >= self.slow)
            kept = reuse.stale(key) if reuse is not None else MISSING
            return default if kept is MISSING else kept
        self.streak = 0
        self._count(self.clock() - began >= self.slow)
        if reuse is not None:
            reuse.put(key, value)
        return value

    def _count(self, slow: bool) -> None:
        self.recent.append(slow)
        size, most = self.window
        if sum(self.recent) >= most and not self.stopped:
            self._stop(f"stopped after {sum(self.recent)} of the last {len(self.recent)} requests timed out "
                       f"or took {self.slow:g}s or more")

    def result(self, drafts: list[dict]) -> "list[dict] | ReadResult":
        if not self.stopped:
            return drafts
        return ReadResult(drafts=drafts, status="partial",
                          note=f"{self.why}; {self.skipped} postings kept from "
                               f"the board's list without their details")


def draft(**values) -> dict:
    missing = [key for key in DRAFT_KEYS if key not in values]
    if missing or len(values) != len(DRAFT_KEYS):
        raise ValueError(f"draft needs exactly {DRAFT_KEYS}; missing {missing}")
    return values


def iso_date(value) -> str | None:
    """The calendar date of an ISO 8601 timestamp, as the feed wrote it."""
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return value[:10]


def epoch_ms_date(value) -> str | None:
    if not isinstance(value, (int, float)) or isinstance(value, bool) or value <= 0:
        return None
    return datetime.fromtimestamp(value / 1000, tz=timezone.utc).date().isoformat()


def department(*parts: str | None) -> str | None:
    """Department and team names joined with ' / ', without repeats."""
    kept: list[str] = []
    for part in parts:
        part = (part or "").strip()
        if part and part.lower() not in (seen.lower() for seen in kept):
            kept.append(part)
    return " / ".join(kept)[:300] or None


_EMPLOYMENT = (
    ("intern", re.compile(r"\bintern(ship)?s?\b|\bco-?op\b|\bapprentice", re.I)),
    ("part-time", re.compile(r"\bpart[- ]?time\b", re.I)),
    ("contract", re.compile(r"\bcontract(or)?\b|\btemp(orary)?\b|\bfixed[- ]term\b|\bseasonal\b|\bfreelance\b", re.I)),
    ("full-time", re.compile(r"\bfull[- ]?time\b|\bpermanent\b|\bregular\b|\bsalaried\b", re.I)),
)


def employment_from_text(text: str | None) -> str:
    """Employment type from a feed's free-text commitment field."""
    if text:
        for kind, pattern in _EMPLOYMENT:
            if pattern.search(text):
                return kind
    return "unknown"


_TITLE_INTERN = re.compile(r"\bintern(ship)?\b|\bco-?op\b", re.I)
_TITLE_CONTRACT = re.compile(
    r"[(\[][^)\]]*\b(contract|contractor|temporary|temp)\b[^)\]]*[)\]]"     # (Contract), (6 Month Contract)
    r"|-\s*(contract|contractor|temporary|temp)\b|\bcontractor\s*$", re.I)
_TITLE_PART_TIME = re.compile(r"\bpart[- ]time\b", re.I)


def employment_from_title(title: str) -> str:
    """Only what a title states outright. 'Contracts Manager' is not a contract role."""
    if _TITLE_INTERN.search(title):
        return "intern"
    if _TITLE_PART_TIME.search(title):
        return "part-time"
    if _TITLE_CONTRACT.search(title):
        return "contract"
    return "unknown"


# Figures that can be pay for each period. The same bounds as the tagger's
# (pipeline/tag/pay.py); tests/collect/test_collect_readers.py checks they agree.
HOUR_MIN, HOUR_MAX = 7, 500
YEAR_MIN, YEAR_MAX = 15_000, 1_500_000


def pay(low, high, currency, period: str | None) -> dict | None:
    """A pay object with basis 'feed', or None when the figures do not fit the contract.

    The contract wants a minimum and a maximum as whole numbers, a three-letter
    currency and a period of year or hour. Nothing is converted or estimated:
    a monthly figure, a single-ended range or a missing currency gives None.

    The figures must also fit the period the feed states. A feed that labels
    "$23 to $25" as yearly (Base Power on Ashby does) has published an
    interval that contradicts its own numbers; the period is not relabelled,
    and the pay is left out for the tagger to read from the posting text.
    """
    if period not in ("year", "hour"):
        return None
    numbers = []
    for value in (low, high):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or value <= 0:
            return None
        numbers.append(int(round(value)))
    if numbers[0] > numbers[1]:
        return None
    floor, ceiling = (HOUR_MIN, HOUR_MAX) if period == "hour" else (YEAR_MIN, YEAR_MAX)
    if not (floor <= numbers[0] and numbers[1] <= ceiling):
        return None
    if not isinstance(currency, str) or not re.fullmatch(r"[A-Za-z]{3}", currency):
        return None
    return {"min": numbers[0], "max": numbers[1], "currency": currency.upper(), "period": period, "basis": "feed"}
