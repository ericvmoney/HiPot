"""A slow host must not hold the run (2026-11-28: GE Vernova's Workday board held
the refresh for 31 hours without three timeouts in a row), and a company's read
that passes the run's limit is dumped, abandoned and skipped.

The server tests run a real local HTTP server through the real Fetcher (real
httpx clients, sockets and threads), with the deadline scaled down to 1 s.
"""
from __future__ import annotations

import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import httpx
import pytest

from pipeline.collect import fetch, normalize, run, workday
from pipeline.collect.fetch import Abandoned, FetchError
from pipeline.collect.state import SeenState


class Clock:
    def __init__(self) -> None:
        self.now = 0.0

    def __call__(self) -> float:
        return self.now


def timeout() -> None:
    raise FetchError("timed out (ReadTimeout: no complete answer within 120s)")


# ----------------------------------------------------------------- the rules

def test_every_other_request_timing_out_stops_the_details():
    clock = Clock()
    details = normalize.Details(clock=clock)
    asked = 0
    for n in range(100):
        def call(n=n):
            nonlocal asked
            asked += 1
            return timeout() if n % 2 else {"ok": n}
        details.ask(call, default={})
    assert details.stopped and asked == 10                     # 5 timeouts among the last 10, never 3 in a row
    result = details.result([{}] * 100)
    assert result.status == "partial"
    assert result.note.startswith("stopped after 5 of the last 10 requests timed out or took 60s or more; 90 postings")


def test_answers_just_inside_the_deadline_stop_the_details():
    clock = Clock()
    details = normalize.Details(clock=clock)

    def slow():
        clock.now += 110                                      # every answer arrives, just inside 120 s
        return {}
    for _ in range(50):
        details.ask(slow)
    assert details.stopped and details.skipped == 45


def test_a_normal_board_is_not_stopped():
    clock = Clock()
    details = normalize.Details(clock=clock)

    def quick():
        clock.now += 2.5                                      # GE Vernova's pace: about 2 s apart
        return {}
    for n in range(2260):
        details.ask(timeout if n % 300 == 0 else quick)       # an occasional timeout is fine
    assert not details.stopped
    assert details.result([]) == []


def test_the_time_budget_stops_the_details():
    clock = Clock()
    details = normalize.Details(clock=clock)

    def call():
        clock.now += 4.0
        return {}
    for _ in range(3000):
        details.ask(call)
    assert details.stopped and details.result([]).note.startswith("stopped after 2 hours, the time allowed for one board")


def test_the_workday_list_is_paged_within_the_budget(monkeypatch):
    monkeypatch.setattr(normalize, "DETAIL_BUDGET", 0.3)

    class SlowList:
        pages = 0

        def post_json(self, url, payload):
            self.pages += 1
            time.sleep(0.1)
            return {"total": 4000, "jobPostings": [{"title": "Job", "externalPath": f"/job/{payload['offset'] + n}"}
                                                    for n in range(20)]}

        def get_json(self, url, params=None):
            raise AssertionError("no details once the time is up")

    fetcher = SlowList()
    result = workday.read("tenant.wd1/Site", fetcher)
    assert 2 <= fetcher.pages <= 5 and result.status == "partial" and len(result.drafts) == 20 * fetcher.pages


# --------------------------------------------- a real server that stalls

@pytest.fixture
def stalling_board(monkeypatch):
    """A local Workday board of 4,000 postings whose detail requests stall in turn."""
    release = threading.Event()
    asked = {"detail": 0}

    class Handler(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def answer(self, data):
            body = json.dumps(data).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_POST(self):
            offset = json.loads(self.rfile.read(int(self.headers["Content-Length"])))["offset"]
            self.answer({"total": 4000, "jobPostings": [
                {"title": f"Job {n}", "externalPath": f"/job/Site/Job_{n}"} for n in range(offset, min(offset + 20, 4000))]})

        def do_GET(self):
            asked["detail"] += 1
            if asked["detail"] % 2:                           # every other request never answers
                release.wait(30)
                return
            self.answer({"jobPostingInfo": {"title": "Job", "location": "Greenville"}})

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.daemon_threads = True
    threading.Thread(target=server.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    monkeypatch.setattr(workday, "addresses", lambda board: (f"{base}/wday/cxs/t/s/jobs", f"{base}/wday/cxs/t/s", f"{base}/s"))
    monkeypatch.setattr(fetch, "RETRY_WAIT", 0.05)
    monkeypatch.setattr(normalize, "SLOW_ASK", 0.5)
    fetcher = fetch.Fetcher(min_interval=0.0, host_intervals={}, deadline=1.0,
                            client_factory=lambda: httpx.Client(timeout=0.5, follow_redirects=False))
    yield fetcher, asked
    release.set()
    server.shutdown()
    fetcher.close()


def test_a_board_that_stalls_every_other_request_finishes(stalling_board):
    fetcher, asked = stalling_board
    started = time.monotonic()
    result = workday.read("t.wd1/s", fetcher)
    # Before: every posting cost one stalled request and one answer, about 0.6 s each
    # here and about two minutes each at the real deadline (GE Vernova: days).
    assert time.monotonic() - started < 20
    assert result.status == "partial" and len(result.drafts) == 4000 and asked["detail"] < 30


# ------------------------------------------------------ the run's watchdog

def test_a_read_past_the_limit_is_dumped_abandoned_and_skipped(tmp_path, monkeypatch):
    dump = open(tmp_path / "dump.txt", "w+", encoding="utf-8")
    monkeypatch.setattr(run, "_fault_file", lambda: dump)
    release = threading.Event()
    fetcher = fetch.Fetcher(client=httpx.Client(transport=httpx.MockTransport(lambda request: httpx.Response(200, json={}))),
                            min_interval=0.0, host_intervals={})
    after: list = []

    def stuck_read(board, fetcher):
        release.wait(30)                                      # the read that never finishes
        try:
            fetcher.get_json("https://example.test/more")
        except Abandoned as error:
            after.append(error)
        return []

    def quick_read(board, fetcher):
        return [{"posting_id": "1", "title": "Engineer", "url": "https://example.test/1", "locations": [],
                 "workplace": None, "employment": "full-time", "pay": None, "posted_date": None,
                 "department": None, "description_text": ""}]

    companies = [{"id": "stuck-co", "name": "Stuck", "ats": {"type": "stuck", "board": "b", "read": "auto"}},
                 {"id": "next-co", "name": "Next", "ats": {"type": "quick", "board": "b", "read": "auto"}}]
    lines: list[str] = []
    monkeypatch.setattr(run, "skip_reason", lambda company, readers, disabled: None)
    raw = run.collect(companies, fetcher, SeenState(), readers={"stuck": stuck_read, "quick": quick_read},
                      now=lambda: "2026-11-29T00:00:00Z", log=lines.append, company_limit=0.5)
    entries = {entry["company_id"]: entry for entry in raw["run"]["companies"]}
    assert entries["stuck-co"]["status"] == "error" and "abandoned" in entries["stuck-co"]["error"]
    assert entries["next-co"]["status"] == "ok" and len(raw["jobs"]) == 1   # the run moved on
    assert any(line.startswith("error    stuck-co: CompanyTimeout") for line in lines)
    dump.seek(0)
    assert "in stuck_read" in dump.read()                     # the fault dump shows where it hung
    release.set()
    for _ in range(50):
        if after:
            break
        time.sleep(0.05)
    assert after, "the abandoned read may ask for nothing more"
    assert fetcher.get_json("https://example.test/ok") == {}  # other threads are unaffected


def test_a_read_within_the_limit_is_returned_as_is():
    assert run.read_within(lambda board, fetcher: [board], "b", None, "co", limit=5) == ["b"]
    with pytest.raises(FetchError):
        run.read_within(lambda board, fetcher: timeout(), "b", None, "co", limit=5)
