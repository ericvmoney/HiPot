"""The faster run of 2026-12-01 (PLAN.md decision 33): posting details kept between runs,
and different sites read at the same time while each site still gets one request at a time."""
from __future__ import annotations

import threading
import time
from datetime import datetime, timedelta, timezone

import httpx
import pytest

from pipeline.collect import normalize, run, workday
from pipeline.collect.fetch import Blocked, FetchError, Fetcher, site_of
from pipeline.collect.reuse import MISSING, DetailCache
from pipeline.collect.state import SeenState

NOW = datetime(2026, 12, 2, 9, 0, tzinfo=timezone.utc)


def kept_at(cache: DetailCache, key: str, value, days_ago: float) -> None:
    stamp = (cache.now - timedelta(days=days_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")
    cache.entries[key] = {"at": stamp, "used": stamp, "value": __import__("json").dumps(value)}


# ------------------------------------------------------------ the kept details

def test_a_kept_answer_is_used_until_it_is_a_week_old():
    cache = DetailCache(now=NOW)
    kept_at(cache, "https://a.example.com/1", {"d": 1}, days_ago=0.5)
    kept_at(cache, "https://a.example.com/2", {"d": 2}, days_ago=7)
    assert cache.fresh("https://a.example.com/1") == {"d": 1}
    assert cache.fresh("https://a.example.com/2") is MISSING        # due again
    assert cache.fresh("https://a.example.com/3") is MISSING        # never asked


def test_about_a_seventh_of_the_kept_answers_are_refreshed_each_day():
    keys = [f"https://acme.wd5.myworkdayjobs.com/job/{n}" for n in range(7000)]
    due_on = []
    for day in range(7):
        cache = DetailCache(now=NOW + timedelta(days=day))
        for key in keys:
            kept_at(cache, key, {}, days_ago=3)
        due_on.append({key for key in keys if cache.due(key, cache.entries[key])})
    assert all(800 < len(due) < 1200 for due in due_on)              # spread, not all on one day
    assert set().union(*due_on) == set(keys)                         # each refreshed within the week


def test_what_a_reader_changes_is_not_what_is_kept():
    cache = DetailCache(now=NOW)
    answer = {"jobPostingInfo": {"title": "Engineer"}}
    cache.put("k", answer)
    answer["jobPostingInfo"]["title"] = "changed"
    first = cache.fresh("k")
    first["jobPostingInfo"]["title"] = "changed again"
    assert cache.fresh("k") == {"jobPostingInfo": {"title": "Engineer"}}


def test_the_file_round_trips_and_forgets_postings_gone_two_weeks(tmp_path):
    path = tmp_path / "details.json.gz"
    cache = DetailCache(path=path, now=NOW)
    cache.put("https://a.example.com/new", {"d": "é"})
    kept_at(cache, "https://a.example.com/gone", {"d": 0}, days_ago=15)
    cache.save()
    again = DetailCache.load(path, now=NOW)
    assert again.fresh("https://a.example.com/new") == {"d": "é"}
    assert "https://a.example.com/gone" not in again.entries


def test_a_damaged_file_starts_empty(tmp_path):
    path = tmp_path / "details.json.gz"
    path.write_bytes(b"not gzip")
    assert DetailCache.load(path, now=NOW).entries == {}


def test_details_use_the_kept_answer_and_keep_new_ones():
    cache = DetailCache(now=NOW)
    kept_at(cache, "old", {"d": "kept"}, days_ago=1)
    details = normalize.Details(reuse=cache)
    asked = []
    call = lambda: asked.append(1) or {"d": "asked"}
    assert details.ask(call, default={}, key="old") == {"d": "kept"} and not asked
    assert details.ask(call, default={}, key="new") == {"d": "asked"} and len(asked) == 1
    assert cache.fresh("new") == {"d": "asked"}
    assert details.ask(call, default={}) == {"d": "asked"} and len(asked) == 2   # no key: always asked


def test_a_failed_refresh_keeps_the_last_known_details():
    cache = DetailCache(now=NOW)
    kept_at(cache, "due", {"d": "last week"}, days_ago=8)

    def fails():
        raise FetchError("HTTP 500")
    details = normalize.Details(reuse=cache)
    assert details.ask(fails, default={}, key="due") == {"d": "last week"}
    assert details.ask(fails, default={}, key="unknown") == {}
    assert cache.stale_used == 1


def test_a_refusal_is_raised_and_never_kept():
    cache = DetailCache(now=NOW)

    def refused():
        raise Blocked("HTTP 403 from a.example.com")
    with pytest.raises(Blocked):
        normalize.Details(reuse=cache).ask(refused, default={}, key="k")
    assert cache.entries == {}


def test_a_second_workday_read_asks_only_for_the_list_and_new_postings():
    class Board:
        def __init__(self, postings):
            self.postings, self.details = postings, []

        def post_json(self, url, payload):
            return {"total": len(self.postings),
                    "jobPostings": [{"title": f"Job {n}", "externalPath": f"/job/J_{n}"} for n in self.postings]}

        def get_json(self, url, params=None):
            self.details.append(url)
            return {"jobPostingInfo": {"title": url.rsplit("_", 1)[1], "jobReqId": url.rsplit("_", 1)[1],
                                       "location": "Austin, TX"}, "similarJobs": [{"title": "x"}]}

    cache = DetailCache(now=NOW)
    first = Board(range(5))
    first.reuse = cache
    assert len(workday.read("t.wd1/s", first)) == 5 and len(first.details) == 5
    assert all("similarJobs" not in entry["value"] for entry in cache.entries.values())
    second = Board([3, 4, 5])
    second.reuse = cache
    drafts = workday.read("t.wd1/s", second)
    assert [draft["posting_id"] for draft in drafts] == ["3", "4", "5"]
    assert [url.rsplit("_", 1)[1] for url in second.details] == ["5"]   # only the new posting


# ----------------------------------------------------- one request per site

@pytest.mark.parametrize("host, site", [
    ("acme.wd5.myworkdayjobs.com", "myworkdayjobs.com"),
    ("boards-api.greenhouse.io", "greenhouse.io"),
    ("careers.acme.co.uk", "acme.co.uk"),
    ("Jobs.Acme.com:443", "acme.com"),
    ("acme.com", "acme.com"),
    ("127.0.0.1:8080", "127.0.0.1"),
])
def test_site_of(host, site):
    assert site_of(host) == site


def overlap_fetcher(delay: float = 0.05):
    """A Fetcher whose transport records the most requests in flight at once, per site."""
    lock, flying, most = threading.Lock(), {}, {}

    def handler(request: httpx.Request) -> httpx.Response:
        site = site_of(request.url.host)
        with lock:
            flying[site] = flying.get(site, 0) + 1
            most[site] = max(most.get(site, 0), flying[site])
            flying["all"] = flying.get("all", 0) + 1
            most["all"] = max(most.get("all", 0), flying["all"])
        time.sleep(delay)
        with lock:
            flying[site] -= 1
            flying["all"] -= 1
        return httpx.Response(200, json={})

    client = httpx.Client(transport=httpx.MockTransport(handler))
    return Fetcher(client=client, min_interval=0.0, host_intervals={}), most


def test_one_site_is_asked_one_request_at_a_time_and_different_sites_at_once():
    fetcher, most = overlap_fetcher()
    urls = ([f"https://t{n}.wd1.myworkdayjobs.com/x" for n in range(4)]
            + [f"https://careers.site{n}.com/x" for n in range(4)])
    threads = [threading.Thread(target=fetcher.get_json, args=(url,)) for url in urls]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert most["myworkdayjobs.com"] == 1              # four tenants, one vendor: one at a time
    assert all(most[f"site{n}.com"] == 1 for n in range(4))
    assert most["all"] >= 3                            # different sites overlapped
    assert fetcher.requests == 8


def test_each_thread_counts_only_its_own_requests():
    # The careers reader caps a company at 25 requests; on the first parallel run it
    # counted other companies' requests too and stopped after 2 of 122 postings.
    fetcher, _ = overlap_fetcher(delay=0.0)
    counts = {}

    def ask(name, n):
        for i in range(n):
            fetcher.get_json(f"https://{name}.example{i}.com/x")
        counts[name] = fetcher.requests_here
    threads = [threading.Thread(target=ask, args=(name, n)) for name, n in (("a", 3), ("b", 5), ("c", 7))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert counts == {"a": 3, "b": 5, "c": 7} and fetcher.requests == 15


def test_the_interval_holds_between_two_threads_on_one_site():
    fetcher = Fetcher(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={}))),
                      min_interval=0.2, host_intervals={})
    ends = []

    def ask(url):
        fetcher.get_json(url)
        ends.append(time.monotonic())
    threads = [threading.Thread(target=ask, args=(f"https://a{n}.example.com/x",)) for n in range(3)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    ends.sort()
    assert ends[1] - ends[0] >= 0.19 and ends[2] - ends[1] >= 0.19


# ------------------------------------------------------- the run in parallel

def made(n: int, url: str) -> dict:
    return {"posting_id": str(n), "title": f"Engineer {n}", "url": url, "locations": [], "workplace": None,
            "employment": "full-time", "pay": None, "posted_date": None, "department": None, "description_text": ""}


def test_sites_are_read_at_once_and_the_output_keeps_registry_order(monkeypatch):
    monkeypatch.setattr(run, "skip_reason", lambda company, readers, disabled: None)
    lock, flying, most, order = threading.Lock(), [0], [0], []

    def read(board, fetcher):
        with lock:
            flying[0] += 1
            most[0] = max(most[0], flying[0])
        time.sleep(0.05 if board != "https://careers.slow.com" else 0.2)
        with lock:
            flying[0] -= 1
            order.append(board)
        return [made(1, f"{board}/jobs/1")]

    boards = ["https://careers.slow.com", "https://jobs.b.com", "https://jobs.c.com", "https://www.c.com"]
    companies = [{"id": f"co-{n}", "name": str(n), "ats": {"type": "other", "board": board, "read": "auto"}}
                 for n, board in enumerate(boards)]
    raw = run.collect(companies, None, SeenState(), readers={"other": read}, now=lambda: "2026-12-02T09:00:00Z",
                      workers=4)
    assert most[0] >= 2                                                    # read at the same time
    assert order[-1] == "https://careers.slow.com"                         # finished last...
    assert [entry["company_id"] for entry in raw["run"]["companies"]] == ["co-0", "co-1", "co-2", "co-3"]  # ...listed first
    assert order.index("https://jobs.c.com") < order.index("https://www.c.com")   # one site, in turn


def test_heaviest_site_groups_start_first():
    companies = [{"id": f"co-{n}", "ats": {"type": "other", "board": board}} for n, board in
                 enumerate(["https://a.com", "https://b.com", "https://careers.b.com", "https://c.com"])]
    groups = run.site_groups(companies, [0, 1, 2, 3], weights={"co-3": 2000, "co-0": 5})
    assert groups == [[3], [0], [1, 2]]


def test_a_posting_two_companies_list_stays_with_the_first_in_the_registry(monkeypatch):
    monkeypatch.setattr(run, "skip_reason", lambda company, readers, disabled: None)
    monkeypatch.setattr(run, "job_id", lambda url, source, title, location: "one-id")   # the same posting

    def read(board, fetcher):
        time.sleep(0.1 if board == "https://a.com" else 0.0)              # the first company finishes last
        return [made(7, "https://shared.example.com/jobs/7")]

    companies = [{"id": f"co-{n}", "name": str(n), "ats": {"type": "other", "board": board, "read": "auto"}}
                 for n, board in enumerate(["https://a.com", "https://b.com"])]
    lines = []
    raw = run.collect(companies, None, SeenState(), readers={"other": read}, now=lambda: "2026-12-02T09:00:00Z",
                      log=lines.append, workers=2)
    assert [job["company_id"] for job in raw["jobs"]] == ["co-0"]
    entries = raw["run"]["companies"]
    assert entries[1]["postings"] == 0 and "duplicate id" in entries[1]["error"]
    assert any(line.startswith("ok       co-0: 1 postings from other (") for line in lines)   # with its time
