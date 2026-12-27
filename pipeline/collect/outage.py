"""A vendor outage does not empty the board (PLAN.md decision 43).

A vendor (the board type: icims, gem) is down in a full run when it has at least
three boards read and every one of them failed with a connection error or an
HTTP 5xx. A 404, a redirect, a refusal (401, 403, 429), a timeout while reading
or a parse error never counts: a wrong board or a block is not an outage.

The postings its companies had in the last raw file are then kept, each with
`stale_since`, the date of the first failed run (kept unchanged on later runs),
for at most MAX_DAYS days. Kept postings are not read: their first_seen and
last_seen stay as they were and the run's entries still say 0 postings. A vendor
that reads again replaces them by itself, because nothing is kept for it.
"""
from __future__ import annotations

import re
from collections import defaultdict
from datetime import date
from typing import Callable

MIN_BOARDS = 3
MAX_DAYS = 14
# Ats types whose "board" is a company's own site, not a vendor's system.
NOT_VENDORS = {"other", "successfactors"}

_DOWN = re.compile(r"HTTP 5\d\d\b|request failed \(|ConnectTimeout|getaddrinfo", re.I)


def is_outage_error(entry: dict) -> bool:
    """True when a run entry failed with a connection error or an HTTP 5xx."""
    return entry["status"] == "error" and bool(_DOWN.search(entry.get("error") or ""))


def vendors_down(entries: list[dict], vendors: set[str] | None = None) -> dict[str, list[str]]:
    """The down vendors of a full run, each with the ids of its companies."""
    boards: dict[str, list[dict]] = defaultdict(list)
    for entry in entries:
        if entry["status"] == "skipped" or entry["ats"] in NOT_VENDORS:
            continue
        boards[entry["ats"]].append(entry)
    return {ats: [entry["company_id"] for entry in group] for ats, group in sorted(boards.items())
            if len(group) >= MIN_BOARDS and all(is_outage_error(entry) for entry in group)}


def keep_stale(raw: dict, previous: dict | None, log: Callable[[str], None] = lambda line: None) -> dict:
    """Add the down vendors' postings from `previous` to the full run `raw` (changed in place).

    Returns raw. `previous` is the earlier raw file, or None."""
    today = date.fromisoformat(raw["run"]["started_at"][:10])
    down = vendors_down(raw["run"]["companies"])
    if not down:
        return raw
    present = {job["id"] for job in raw["jobs"]}
    entries = {entry["company_id"]: entry for entry in raw["run"]["companies"]}
    for ats, company_ids in down.items():
        wanted = set(company_ids)
        kept, expired, since = [], 0, []
        for job in (previous or {}).get("jobs", []):
            if job["company_id"] not in wanted or job["source"]["ats"] != ats or job["id"] in present:
                continue
            first = job.get("stale_since") or today.isoformat()
            if (today - date.fromisoformat(first)).days > MAX_DAYS:
                expired += 1
                continue
            kept.append({**job, "stale_since": first})
            since.append(first)
        raw["jobs"] += kept
        present.update(job["id"] for job in kept)
        for job in kept:
            entry = entries[job["company_id"]]
            note = "earlier postings kept as stale (vendor down)"
            if note not in (entry["error"] or ""):
                entry["error"] = "; ".join(part for part in (entry["error"], note) if part)[:500]
        began = min(since) if since else today.isoformat()
        tail = f", {expired} expired" if expired else ""
        log(f"VENDOR DOWN: {ats} {len(company_ids)}/{len(company_ids)} failed since {began}, "
            f"{len(kept)} postings kept{tail}")
    raw["jobs"].sort(key=lambda job: (job["company_id"], job["title"].lower(), job["id"]))
    return raw
