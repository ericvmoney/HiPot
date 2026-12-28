"""Collect every posting from the public feeds of the companies in the registry.

    uv run python -m pipeline.collect [--company <id>] [--out data/jobs.raw.json]
    uv run python -m pipeline.collect --changed-since <commit before an apply>

Writes a raw jobs file (schema/raw-jobs-file.schema.json). A run of chosen
companies (--company, --changed-since) is merged into the existing file
(merge_runs): those companies' postings are replaced, every other company's are
kept. --no-merge writes the chosen companies alone. A company is
collected when it is listed (tools.validate.is_listed: clean tech, or in an
adjacent category, decision 23) and its ATS has a reader and a board token,
whatever its startup status: established companies are collected too (PLAN.md
decision 14), and the board decides what it shows.
Every other company gets a `skipped` entry with the reason. One company
failing does not stop the run.
"""
from __future__ import annotations

import argparse
import faulthandler
import json
import re
import subprocess
import sys
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlsplit
from typing import Callable

import yaml

from pipeline.collect import normalize
from pipeline.collect import (adp, ashby, bamboohr, breezy, careers, gem, greenhouse, gusto, icims, jazzhr, jobvite, lever, oracle,
                              paylocity, recruitee, rippling, smartrecruiters, successfactors, teamtailor, ukg, weekly, workable, workday)
from pipeline.collect.fetch import Blocked, Fetcher, RecordingFetcher, ReplayFetcher, site_of
from pipeline.collect import outage, reuse
from pipeline.collect.reuse import DetailCache
from pipeline.collect.locations import decide_workplace, metros_for
from pipeline.collect.probe_careers import AGGREGATORS
from pipeline.collect.state import DEFAULT_RUNS, DEFAULT_STATE, SeenState, record_run, write_json_atomic
from pipeline.collect.text import clip
from pipeline.io import ROOT, load_json, load_yaml
from pipeline.seed.import_old_hub import job_id, parse_source
from tools.validate import is_listed

DEFAULT_OUT = ROOT / "data" / "jobs.raw.json"
# The last-resort guard on one company's read: well above GE Vernova's 75 minutes
# and the readers' own two-hour budget (normalize.DETAIL_BUDGET).
COMPANY_LIMIT = 3 * 3600.0
# Site groups read at once (PLAN.md decision 33, 2026-12-01). Each site still gets one
# request at a time (fetch.site_of); this only lets different sites overlap.
WORKERS = 8


class CompanyTimeout(Exception):
    """A company's read passed COMPANY_LIMIT and was abandoned."""


def _fault_file():
    """Where a fault dump goes: the run's stderr (the refresh log), if it is a real file."""
    for stream in (sys.stderr, sys.__stderr__):
        try:
            stream.fileno()
            return stream
        except (AttributeError, OSError, ValueError):
            continue
    return None


def read_within(read: Callable, board: str, fetcher, name: str, limit: float = COMPANY_LIMIT):
    """Run one company's read on its own thread and wait at most `limit` seconds.

    Past the limit, faulthandler writes every thread's stack to the log, the read
    is abandoned (the fetcher refuses its further requests) and CompanyTimeout is
    raised, so the run moves on to the next company."""
    outcome: dict = {}

    def work() -> None:
        try:
            outcome["value"] = read(board, fetcher)
        except BaseException as error:  # handed to the caller below
            outcome["error"] = error

    worker = threading.Thread(target=work, daemon=True, name=f"read {name}")
    worker.start()
    worker.join(limit)
    if worker.is_alive():
        # Written by this waiting thread, not by a timer: several companies are read
        # at once since 2026-12-01, and faulthandler keeps only one timer per process.
        dump = _fault_file()
        if dump is not None:
            faulthandler.dump_traceback(file=dump, all_threads=True)
            dump.flush()
        if hasattr(fetcher, "abandon"):
            fetcher.abandon(worker)
        raise CompanyTimeout(f"the read passed {limit / 3600:g} hours and was abandoned "
                             "(a dump of every thread's stack is in the log)")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]
READERS: dict[str, Callable] = {
    "greenhouse": greenhouse.read,
    "lever": lever.read,
    "ashby": ashby.read,
    "workable": workable.read,
    "recruitee": recruitee.read,
    "jazzhr": jazzhr.read,
    "teamtailor": teamtailor.read,
    "gem": gem.read,
    "paylocity": paylocity.read,
    "workday": workday.read,
    # Oracle Recruiting Cloud candidate sites: the public candidate API on the company's Oracle host.
    "oracle": oracle.read,
    "icims": icims.read,                     # Terms of Use, Prohibited Uses (robots)
    # SAP SuccessFactors career sites, on the company's own domain: the sitemap
    # and US posting pages only, never the robots-disallowed /services/ search.
    "successfactors": successfactors.read,
    # These vendors' terms restrict automated reading. They run by the owner's
    # decision of 2026-11-24 (PLAN.md decision 6, recorded as a risk there);
    # each can be turned off for a run with --disable-reader TYPE.
    "rippling": rippling.read,                 # User Terms section 2.2
    "bamboohr": bamboohr.read,                 # Terms of Service section 4.2
    "smartrecruiters": smartrecruiters.read,   # SAP API Policy 2.2.2(b); robots.txt
    "breezy": breezy.read,                     # Terms of Service section 5(ix)
    "jobvite": jobvite.read,                   # Terms of Use, Intellectual Property and Restrictions
    "gusto": gusto.read,                       # Acceptable Use Policy, Technical Prohibitions (decision 46)
    # Listings robots.txt disallows, read at most weekly (decision 24): main()
    # wraps these two in weekly.reader. ADP's robots.txt redirects to a sign-in
    # page, which is never asked; only the public career-center list is read.
    "ukg": ukg.read,                           # terms page answered 403; quoted as barring scrapers
    "adp": adp.read,                           # adp.com/legal.aspx sections 3 and 10
    # Companies' own careers pages; the board is the careers page address.
    # Follows a company's LinkedIn jobs where its page sends candidates there
    # (LinkedIn User Agreement 8.2 restricts automated access; decision 12).
    "other": careers.read,
}
HOSTS = {"greenhouse": "boards-api.greenhouse.io", "lever": "api.lever.co", "ashby": "api.ashbyhq.com",
         "rippling": "api.rippling.com", "workable": "apply.workable.com",
         # Each BambooHR company has its own host; a 429 from one stops them all.
         "bamboohr": "bamboohr.com", "smartrecruiters": "api.smartrecruiters.com",
         # Each Recruitee company has its own host; a 429 from one stops them all.
         "recruitee": "recruitee.com", "jazzhr": "app.jazz.co",
         # Each Breezy company has its own host; a 429 from one stops them all.
         "breezy": "breezy.hr",
         # Teamtailor careers sites are on teamtailor.com or the company's own domain.
         "teamtailor": "teamtailor.com", "gem": "api.gem.com",
         "paylocity": "recruiting.paylocity.com",
         # Each Workday tenant has its own host; a 429 from one stops them all.
         "workday": "myworkdayjobs.com", "icims": "icims.com", "jobvite": "jobs.jobvite.com",
         "gusto": "jobs.gusto.com",
         "ukg": "ultipro.com", "adp": "workforcenow.adp.com"}
WEEKLY = ("ukg", "adp")          # decision 24
# Readers whose board is a site's own address: a 429 there says nothing about other sites.
OWN_SITE = {"other", "successfactors"}
COLLECT_TIERS = ("core", "enabling")   # clean tech; kept for readers of this module. Listing decides collection.


def utc_now() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


# The board shapes some readers need. A board that does not fit is skipped
# with the reason, and `--check-boards` lists them all before a run.
BOARD_SHAPES = {
    "workday": (re.compile(r"^[A-Za-z0-9_-]+\.wd\d+/[A-Za-z0-9_.\-]+$"), "'{tenant}.wd{N}/{site}', e.g. 'solvenergy.wd1/SOLV_External_Career'"),
    "oracle": (re.compile(r"^[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*/[A-Za-z0-9_]+$"),
               "'{pod}/{site}': the host before .oraclecloud.com and the candidate site, e.g. 'efds.fa.em5/CX_1'"),
    "paylocity": (re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}(/[A-Za-z0-9-]+)?$"),
                  "the company GUID from recruiting.paylocity.com/recruiting/jobs/All/{GUID}"),
    "other": (re.compile(r"^https://[^/\s]+\.[^/\s]+"), "the careers page's https address"),
    "successfactors": (re.compile(r"^https://[^/\s]+\.[^/\s]+/?$"), "the career site's https address, e.g. 'https://careers.vestas.com'"),
    "jobvite": (re.compile(r"^[A-Za-z0-9_-]+$"), "the career site's company name from jobs.jobvite.com/{company}/jobs"),
    "gusto": (re.compile(r"^[A-Za-z0-9_-]+-[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$"),
              "the last part of the board's address, jobs.gusto.com/boards/{name}-{id}"),
    "ukg": (re.compile(r"^recruiting\d*\.ultipro\.com/[A-Za-z0-9]+/JobBoard/[0-9a-fA-F-]{36}$"),
            "'{host}/{tenant}/JobBoard/{board id}', e.g. 'recruiting.ultipro.com/POW1009POWS/JobBoard/42398959-...'"),
    "adp": (re.compile(r"^(?:[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
                       r"|https://workforcenow\.adp\.com/\S*[?&]cid=[0-9a-fA-F-]{36}\S*)$"),
            "the career center's cid, or its workforcenow.adp.com address with cid="),
    "teamtailor": (re.compile(r"^(?!(?:na|www|app|career|careers|jobs)$)[A-Za-z0-9.-]+$"),
                   "the careers site's host, or its subdomain on teamtailor.com (not a region prefix like 'na')"),
}


def board_problem(company: dict) -> str | None:
    """Why a company's board cannot be read by its reader, or None."""
    ats, board = company["ats"]["type"], company["ats"]["board"]
    shape = BOARD_SHAPES.get(ats)
    if board and shape and not shape[0].match(board):
        return f"{ats} board {board!r} is not in the form the reader needs: {shape[1]}"
    if ats in OWN_SITE and board and AGGREGATORS.search(urlsplit(board).netloc):
        return f"careers board {board!r} is an aggregator's page; roles come only from the company's own pages"
    return None


def skip_reason(company: dict, readers: dict = READERS, disabled=()) -> str | None:
    """Why a company is not collected, or None when it is."""
    # The same rule as the board's listing (decision 23): clean tech, or any adjacent
    # category. Before 2026-11-30 this checked the climate tier only, so companies
    # listed for an adjacent category alone (Boeing, Skydio…) were never read.
    if not is_listed(company):
        return f"not collected: climate tier is '{company['climate']['tier']}' and no adjacent category"
    if company.get("read") == "none":
        return "not collected: the registry says read: none"
    # 'read: manual' does not stop a company being collected: the field says
    # how its board was read before there was a reader for its system.
    ats = company["ats"]["type"]
    if ats not in readers:
        if ats in disabled:
            return f"{ats}: reader turned off for this run (--disable-reader {ats})"
        return f"no reader for {ats}"
    if not company["ats"]["board"]:
        return f"no board token for {ats}"
    problem = board_problem(company)
    if problem:
        return f"not collected: {problem}"
    return None


def finish(made: dict, company: dict, state: SeenState, now: str) -> dict:
    """Turn a reader's draft into a raw job."""
    ats, board = company["ats"]["type"], company["ats"]["board"]
    title = " ".join(made["title"].split())[:200]
    url = made["url"]
    if not title:
        raise ValueError("posting has no title")
    if not url.startswith("https://"):
        raise ValueError(f"posting address is not https: {url[:80]!r}")
    if not made["posting_id"]:
        raise ValueError("posting has no id")

    # The address is parsed the way the seed import parsed it, so a posting the
    # old hub listed keeps the same id. When the address is on the company's
    # own site the feed's board and posting id are used instead.
    source = parse_source(url)
    if not (source["ats"] == ats and source["board"] and source["posting_id"]):
        source = {"ats": ats, "board": board, "posting_id": made["posting_id"]}
    location_text = "; ".join(location["text"] for location in made["locations"])
    identifier = job_id(url, source, title, location_text)
    first_seen, last_seen = state.observe(identifier, now)
    return {
        "id": identifier,
        "company_id": company["id"],
        "title": title,
        "url": url,
        "source": {**source, "read": "auto"},
        "locations": made["locations"],
        "metros": metros_for(made["locations"]),
        "workplace": decide_workplace(made["workplace"], [l["text"] for l in made["locations"]], title),
        "employment": made["employment"],
        "pay": made["pay"],
        "posted_date": made["posted_date"],
        "first_seen": first_seen,
        "last_seen": last_seen,
        "department": made["department"],
        "description_text": clip(made["description_text"]),
    }


def shared_workday_postings(jobs: list[dict], entries: list[dict], order: list[str],
                            log: Callable[[str], None] = lambda line: None) -> list[dict]:
    """One posting per requisition within a Workday tenant.

    A company can list the same requisition on two sites of one tenant (Canadian
    Solar's 'CanadianSolar' and 'eStorage' sites share 67). When two companies
    read such sites, the posting stays with the company whose site listed fewer
    postings this run: a narrower site is a subsidiary's or a brand's. A tie goes
    to the company that comes first in the registry. The other company's copy is
    dropped and its run entry says where the postings were left.
    """
    workday_jobs = [job for job in jobs if job["source"]["ats"] == "workday" and job["source"].get("posting_id")]
    site_size = Counter((job["company_id"], job["source"]["board"]) for job in workday_jobs)
    rank = {company_id: index for index, company_id in enumerate(order)}
    groups: dict[tuple[str, str], list[dict]] = {}
    for job in workday_jobs:
        tenant = job["source"]["board"].split(".", 1)[0].lower()
        groups.setdefault((tenant, job["source"]["posting_id"]), []).append(job)
    dropped_ids: set[int] = set()
    left_with: dict[str, Counter] = {}
    for copies in groups.values():
        if len({job["company_id"] for job in copies}) < 2:
            continue
        keeper = min(copies, key=lambda job: (site_size[(job["company_id"], job["source"]["board"])],
                                              rank.get(job["company_id"], len(rank))))
        for job in copies:
            if job["company_id"] != keeper["company_id"]:
                dropped_ids.add(id(job))
                left_with.setdefault(job["company_id"], Counter())[keeper["company_id"]] += 1
    if not dropped_ids:
        return jobs
    by_company = {entry["company_id"]: entry for entry in entries}
    for company_id, keepers in left_with.items():
        entry = by_company.get(company_id)
        note = "; ".join(f"{count} postings left under {keeper}, which reads a narrower site on the same Workday tenant"
                         for keeper, count in keepers.most_common())
        if entry:
            entry["postings"] -= sum(keepers.values())
            entry["error"] = "; ".join(part for part in (entry["error"], note) if part)[:500]
        log(f"shared   {company_id}: {note}")
    return [job for job in jobs if id(job) not in dropped_ids]


def _entry(company: dict, status: str, postings: int = 0, error: str | None = None) -> dict:
    return {
        "company_id": company["id"], "ats": company["ats"]["type"], "status": status,
        "postings": postings, "error": error[:500] if error else None,
    }


def primary_host(company: dict) -> str:
    """The host a company's read starts on: its careers site, or its system's feed host."""
    ats, board = company["ats"]["type"], company["ats"]["board"]
    # A careers page is on the company's own host; one site's 429 says
    # nothing about the others.
    return urlsplit(board).netloc.lower() if ats in OWN_SITE else HOSTS.get(ats, ats)


def site_groups(companies: list[dict], indices: list[int], weights: dict | None = None) -> list[list[int]]:
    """The companies to read, grouped by the site their read starts on, heaviest group first.

    One group is read by one worker, in registry order, so companies on one site never
    wait for each other's queue (fetch.site_of), and a slow site holds one worker only.
    A group's weight is its companies' postings in the last run plus one each, so the
    largest boards (GE Vernova's Workday site) start first and finish in time."""
    weights = weights or {}
    groups: dict[str, list[int]] = {}
    for index in indices:
        groups.setdefault(site_of(primary_host(companies[index])), []).append(index)
    weight = lambda members: sum(1 + weights.get(companies[index]["id"], 0) for index in members)
    return sorted(groups.values(), key=lambda members: (-weight(members), members[0]))


def collect(
    companies: list[dict],
    fetcher: Fetcher,
    state: SeenState,
    readers: dict | None = None,
    now: Callable[[], str] = utc_now,
    log: Callable[[str], None] = lambda line: None,
    disabled=(),
    company_limit: float = COMPANY_LIMIT,
    workers: int = WORKERS,
    weights: dict | None = None,
) -> dict:
    """Run every reader and return the raw jobs file as a dict. Each company's
    read gets at most `company_limit` seconds (read_within).

    Up to `workers` site groups are read at once (site_groups); the fetcher keeps
    each site to one request at a time. The run's entries and postings come out
    in registry order whatever order the reads finished in."""
    readers = READERS if readers is None else readers
    started = now()
    limited_hosts: set[str] = set()
    guard = threading.Lock()           # the seen state, the log and the limited hosts
    outcomes: list[tuple[dict, list[dict]] | None] = [None] * len(companies)
    to_read = []
    for index, company in enumerate(companies):
        reason = skip_reason(company, readers, disabled)
        if reason:
            outcomes[index] = (_entry(company, "skipped", error=reason), [])
        else:
            to_read.append(index)

    def say(line: str) -> None:
        with guard:
            log(line)

    def read_one(company: dict) -> tuple[dict, list[dict]]:
        ats, board = company["ats"]["type"], company["ats"]["board"]
        host = primary_host(company)
        if host in limited_hosts:
            say(f"blocked  {company['id']}: {host} is rate limiting")
            return _entry(company, "blocked", error=f"not requested: {host} answered HTTP 429 earlier in this run"), []
        began = time.monotonic()
        took = lambda: f" ({time.monotonic() - began:.0f} s)"
        try:
            result = read_within(readers[ats], board, fetcher, company["id"], company_limit)
            if isinstance(result, normalize.ReadResult):
                drafts, status, note_from_reader = result.drafts, result.status, result.note
                stamp = result.seen_at or now()
            else:
                drafts, status, note_from_reader = result, "ok", None
                stamp = now()
            kept, dropped, ids = [], Counter(), set()
            with guard:                # the seen state is shared
                for made in drafts:
                    try:
                        job = finish(made, company, state, stamp)
                    except ValueError as error:
                        dropped[str(error)[:80]] += 1
                        continue
                    if job["id"] in ids:
                        dropped["duplicate id"] += 1
                        continue
                    ids.add(job["id"])
                    kept.append(job)
        except Blocked as error:
            if "429" in str(error):
                with guard:
                    limited_hosts.add(host)
            say(f"blocked  {company['id']}: {error}{took()}")
            return _entry(company, "blocked", error=str(error)), []
        except Exception as error:  # one company failing must not stop the run
            say(f"error    {company['id']}: {type(error).__name__}: {error}{took()}")
            return _entry(company, "error", error=f"{type(error).__name__}: {error}"), []
        note = "".join(f"; dropped {n} ({why})" for why, n in dropped.items())
        extra = f" [{note_from_reader}]" if note_from_reader else ""
        say(f"{status:<8} {company['id']}: {len(kept)} postings from {ats}{note}{extra}{took()}")
        return _entry(company, status, postings=len(kept), error=note_from_reader), kept

    def read_group(members: list[int]) -> None:
        for index in members:
            outcomes[index] = read_one(companies[index])

    groups = site_groups(companies, to_read, weights)
    if workers <= 1 or len(groups) <= 1:
        for members in groups:
            read_group(members)
    else:
        with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="site") as pool:
            for future in [pool.submit(read_group, members) for members in groups]:
                future.result()

    return _assemble(companies, outcomes, started, now(), log)


def _assemble(companies: list[dict], outcomes: list, started: str, finished: str,
              log: Callable[[str], None]) -> dict:
    """The raw jobs file from each company's (entry, postings), in registry order.
    A company whose outcome is None gets no entry."""
    # Registry order from here on: a posting two companies both list stays with the first.
    entries, jobs, seen_ids = [], [], set()
    for company, outcome in zip(companies, outcomes):
        if outcome is None:
            continue
        entry, kept = outcome
        doubles = [job for job in kept if job["id"] in seen_ids]
        if doubles:
            entry["postings"] -= len(doubles)
            note = f"dropped {len(doubles)} (duplicate id of another company's posting)"
            entry["error"] = "; ".join(part for part in (entry["error"], note) if part)[:500]
            log(f"shared   {company['id']}: {note}")
        jobs += [job for job in kept if job["id"] not in seen_ids]
        seen_ids.update(job["id"] for job in kept)
        entries.append(entry)

    jobs = shared_workday_postings(jobs, entries, [company["id"] for company in companies], log)
    jobs.sort(key=lambda job: (job["company_id"], job["title"].lower(), job["id"]))
    return {
        "schema_version": 0,
        "generated_at": finished,
        "run": {"started_at": started, "finished_at": finished, "companies": entries},
        "jobs": jobs,
    }


def _board_key(company: dict) -> tuple:
    """What decides how a company is read: its board, the read field, and whether it is listed."""
    return (company["ats"]["type"], company["ats"]["board"], company.get("read"), is_listed(company))


def changed_since(before: list[dict], after: list[dict]) -> list[str]:
    """Ids, in registry order, of the companies in `after` that are new since `before`
    or whose board, read field or listing changed."""
    earlier = {company["id"]: _board_key(company) for company in before}
    return [company["id"] for company in after if earlier.get(company["id"]) != _board_key(company)]


def registry_at(ref: str, path: Path) -> list[dict]:
    """The registry file as it was at a git commit (e.g. the commit before an apply)."""
    shown = subprocess.run(["git", "show", f"{ref}:./{path.name}"], cwd=path.parent, capture_output=True,
                           text=True, encoding="utf-8")
    if shown.returncode != 0:
        raise ValueError(f"git show {ref}:{path.name} failed: {shown.stderr.strip()[:200]}")
    return yaml.safe_load(shown.stdout)["companies"]


def merge_runs(previous: dict, fresh: dict, companies: list[dict], readers: dict = READERS, disabled=(),
               log: Callable[[str], None] = lambda line: None) -> dict:
    """A run of some companies (`fresh`) folded into the last full raw jobs file.

    The companies read in `fresh` take their new entries and postings; their earlier
    postings all go, so a board a company no longer has leaves nothing behind. Every
    other company in the registry keeps its earlier entry and postings, except:
      - one no longer collected (skip_reason) gets a skipped entry and no postings;
      - one whose system changed since its earlier entry keeps nothing (read it again);
      - one no longer in the registry is left out.
    The run times are this run's; each carried posting keeps its own last_seen."""
    fresh_entries = {entry["company_id"]: entry for entry in fresh["run"]["companies"]}
    fresh_jobs: dict[str, list] = {}
    for job in fresh["jobs"]:
        fresh_jobs.setdefault(job["company_id"], []).append(job)
    earlier_entries = {entry["company_id"]: entry for entry in previous["run"]["companies"]}
    earlier_jobs: dict[str, list] = {}
    for job in previous["jobs"]:
        earlier_jobs.setdefault(job["company_id"], []).append(job)

    outcomes: list = []
    for company in companies:
        cid, ats = company["id"], company["ats"]["type"]
        if cid in fresh_entries:
            kept = fresh_jobs.get(cid, [])
            if not kept and outage.is_outage_error(fresh_entries[cid]):
                # Read again alone and failed the same way: postings already marked
                # stale stay marked (a partial run cannot say a vendor is up or down).
                kept = [job for job in earlier_jobs.get(cid, []) if job.get("stale_since")]
            outcomes.append((fresh_entries[cid], kept))
            continue
        reason = skip_reason(company, readers, disabled)
        if reason:
            if earlier_jobs.get(cid):
                log(f"dropped  {cid}: {len(earlier_jobs[cid])} earlier postings ({reason})")
            outcomes.append((_entry(company, "skipped", error=reason), []))
            continue
        entry = earlier_entries.get(cid)
        if entry is None:
            outcomes.append(None)
            continue
        if entry["ats"] != ats:
            log(f"dropped  {cid}: {len(earlier_jobs.get(cid, []))} earlier postings from {entry['ats']}; "
                f"its board is now {ats}, not read in this run")
            outcomes.append(None)
            continue
        outcomes.append((dict(entry), [job for job in earlier_jobs.get(cid, []) if job["source"]["ats"] == ats]))
    return _assemble(companies, outcomes, fresh["run"]["started_at"], fresh["run"]["finished_at"], log)


def last_postings(path: Path) -> dict[str, int]:
    """Postings per company in the last run's raw file, for ordering the site groups."""
    try:
        with open(path, encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return {}
    return dict(Counter(job.get("company_id") for job in raw.get("jobs", [])))


def summary(raw: dict) -> str:
    statuses = Counter(entry["status"] for entry in raw["run"]["companies"])
    by_ats = Counter(job["source"]["ats"] for job in raw["jobs"])
    workplace = Counter(job["workplace"] for job in raw["jobs"])
    lines = [
        f"{len(raw['jobs'])} postings; companies: " + ", ".join(f"{k} {v}" for k, v in sorted(statuses.items())),
        "by ATS: " + (", ".join(f"{k} {v}" for k, v in sorted(by_ats.items())) or "none"),
        "workplace: " + (", ".join(f"{k} {v}" for k, v in sorted(workplace.items())) or "none"),
        f"with structured pay: {sum(job['pay'] is not None for job in raw['jobs'])}",
    ]
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m pipeline.collect", description=__doc__.split("\n\n")[0])
    parser.add_argument("--company", action="append", help="collect only this company id (may be repeated)")
    parser.add_argument("--changed-since", metavar="GIT_REF",
                        help="collect only the companies that are new since the registry at this commit, or whose "
                             "board, read field or listing changed (with --company, both)")
    parser.add_argument("--no-merge", action="store_true",
                        help="with --company or --changed-since, write only those companies; by default their "
                             "results replace their part of the existing --out file and every other company is kept")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--companies", type=Path, default=ROOT / "companies.yml")
    parser.add_argument("--state", type=Path, default=DEFAULT_STATE, help="first-seen state file")
    parser.add_argument("--careers-state", type=Path, default=careers.STATE_PATH,
                        help="careers-page reader state (weekly reads where robots.txt disallows)")
    parser.add_argument("--runs", type=Path, default=DEFAULT_RUNS,
                        help="run history: per run, the companies read (not written with --replay)")
    parser.add_argument("--greenhouse-pay", action="store_true",
                        help="one extra request per Greenhouse posting to read its structured pay range")
    parser.add_argument("--check-boards", action="store_true",
                        help="list collectable companies whose board is not in the form its reader needs, then stop")
    parser.add_argument("--disable-reader", action="append", default=[], metavar="TYPE", choices=sorted(READERS),
                        help="do not run this reader in this run (a vendor or company objected); may be repeated")
    parser.add_argument("--record", type=Path, metavar="DIR",
                        help="also save every raw feed answer here (data/fixtures-live is ignored by git)")
    parser.add_argument("--replay", type=Path, metavar="DIR",
                        help="read saved answers from here instead of the network")
    parser.add_argument("--workers", type=int, default=WORKERS,
                        help=f"site groups read at once (default {WORKERS}); each site still gets one request at a time")
    parser.add_argument("--details", type=Path, default=reuse.PATH,
                        help="posting details kept from earlier runs (pipeline/collect/reuse.py)")
    parser.add_argument("--no-reuse", action="store_true",
                        help="ask every posting's details again (the kept ones are refreshed and saved)")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")   # an error message may hold text the console cannot show

    companies = load_yaml(args.companies)["companies"]
    if args.check_boards:
        problems = [(company["id"], board_problem(company)) for company in companies
                    if is_listed(company) and company.get("read") != "none"]
        problems = [(cid, why) for cid, why in problems if why]
        for cid, why in problems:
            print(f"{cid}: {why}")
        print(f"{len(problems)} boards to fix" if problems else "every board is in the form its reader needs")
        return 1 if problems else 0
    registry = companies
    wanted: set[str] | None = None
    if args.company:
        known = {company["id"] for company in companies}
        unknown = [name for name in args.company if name not in known]
        if unknown:
            print(f"Not in {args.companies.name}: {', '.join(unknown)}", file=sys.stderr)
            return 2
        wanted = set(args.company)
    if args.changed_since:
        try:
            changed = changed_since(registry_at(args.changed_since, args.companies), companies)
        except ValueError as error:
            print(error, file=sys.stderr)
            return 2
        print(f"{len(changed)} companies new or with a changed board since {args.changed_since}")
        wanted = (wanted or set()) | set(changed)
    if wanted is not None:
        companies = [company for company in companies if company["id"] in wanted]
    previous = None
    if wanted is not None and not args.no_merge:
        try:
            previous = load_json(args.out)
        except (OSError, ValueError):
            print(f"No earlier {args.out.name} to merge into: writing only the {len(companies)} companies read")

    readers = dict(READERS)
    careers_context = careers.Context.load(args.careers_state)
    readers["other"] = lambda board, fetcher: careers.read(board, fetcher, careers_context)
    for name in WEEKLY:
        readers[name] = weekly.reader(name, READERS[name], careers_context)
    for name in args.disable_reader:
        readers.pop(name, None)
    if args.greenhouse_pay:
        readers["greenhouse"] = lambda board, fetcher: greenhouse.read(board, fetcher, with_pay=True)

    state = SeenState.load(args.state)
    if state.primed_from_seed:
        print(f"No state file yet: took first-seen dates for {state.primed_from_seed} postings from the seed data")
    details = None
    if args.replay:
        fetcher = ReplayFetcher(args.replay)
    elif args.record:
        fetcher = RecordingFetcher(args.record)       # records every answer, so nothing is reused
    else:
        fetcher = Fetcher()
        details = DetailCache.load(args.details)
        if args.no_reuse:
            details.refresh_days = 0                  # every kept answer is due
        fetcher.reuse = details
    weights = last_postings(args.out)
    try:
        raw = collect(companies, fetcher, state, readers=readers, log=print, disabled=set(args.disable_reader),
                      workers=args.workers, weights=weights)
    finally:
        fetcher.close()
    careers_context.save()
    if details is not None:
        details.save()
        print(details.summary())
    state.forget_old(raw["generated_at"])
    if not args.replay:
        record_run(raw, args.runs)                    # the run history names only the companies read
    if wanted is None:
        # Only a full run can say a vendor is down (decision 43); a partial run
        # leaves the earlier postings, stale_since marks included, as they were.
        try:
            earlier = load_json(args.out)
        except (OSError, ValueError):
            earlier = None
        outage.keep_stale(raw, earlier, log=print)
    if previous is not None:
        read = len(raw["run"]["companies"])
        raw = merge_runs(previous, raw, registry, readers, set(args.disable_reader), log=print)
        print(f"merged {read} companies read now into {args.out.name}: "
              f"{len(raw['run']['companies'])} companies, {len(raw['jobs'])} postings")
    write_json_atomic(raw, args.out)
    state.save(args.state)

    print(summary(raw))
    print(f"{fetcher.requests} requests; wrote {args.out}")
    return 0
