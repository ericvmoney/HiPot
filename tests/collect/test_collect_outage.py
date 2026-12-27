"""Decision 43: a vendor outage does not empty the board."""
from __future__ import annotations

from collect_helpers import company
from pipeline.collect import outage, run

DOWN = "FetchError: HTTP 503"
DNS = "FetchError: request failed (ConnectError: [Errno 11001] getaddrinfo failed)"


def entry(cid, ats="icims", status="error", error=DNS, postings=0):
    return {"company_id": cid, "ats": ats, "status": status, "postings": postings, "error": error}


def job(cid, jid, ats="icims", **more):
    return {"id": jid, "company_id": cid, "title": jid, "source": {"ats": ats, "board": cid, "posting_id": jid, "read": "auto"},
            "first_seen": "2026-11-01T00:00:00Z", "last_seen": "2026-12-17T00:00:00Z", **more}


def raw_of(entries, jobs=(), day="2026-12-27"):
    return {"run": {"started_at": f"{day}T05:00:00Z", "finished_at": f"{day}T06:00:00Z", "companies": entries}, "jobs": list(jobs)}


def three(**kw):
    return [entry(f"c{n}", **kw) for n in range(3)]


def test_three_boards_all_down_is_an_outage():
    assert outage.vendors_down(three()) == {"icims": ["c0", "c1", "c2"]}
    assert outage.vendors_down(three(error=DOWN, ats="gem")) == {"gem": ["c0", "c1", "c2"]}


def test_two_boards_are_not_a_vendor_outage():
    assert outage.vendors_down(three()[:2]) == {}


def test_one_good_board_means_the_vendor_is_up():
    entries = three()
    entries[0] = entry("c0", status="ok", error=None, postings=4)
    assert outage.vendors_down(entries) == {}


def test_404_redirect_and_refusal_never_count():
    for why in ("FetchError: HTTP 404: no board at this address", "FetchError: HTTP 302: redirected to x",
                "FetchError: HTTP 403"):
        entries = three()
        entries[2] = entry("c2", error=why)
        assert outage.vendors_down(entries) == {}, why
    entries = three()
    entries[2] = entry("c2", status="blocked", error="HTTP 429 from host")
    assert outage.vendors_down(entries) == {}


def test_a_vendor_of_404s_is_not_down():
    assert outage.vendors_down(three(error="FetchError: HTTP 404: no board at this address")) == {}


def test_skipped_boards_and_careers_pages_are_not_counted():
    entries = three() + [entry("s", status="skipped", error="read: none")]
    assert outage.vendors_down(entries) == {"icims": ["c0", "c1", "c2"]}
    assert outage.vendors_down(three(ats="other")) == {}


def test_kept_postings_are_marked_with_the_first_failed_day_and_stay_unread():
    old = [job("c0", "a"), job("c1", "b"), job("zz", "z")]
    raw = raw_of(three(), [job("zz", "z2", ats="greenhouse")])
    lines = []
    outage.keep_stale(raw, raw_of([], old), lines.append)
    kept = {j["id"]: j for j in raw["jobs"]}
    assert set(kept) == {"a", "b", "z2"}                       # another company's old posting is not kept
    assert kept["a"]["stale_since"] == "2026-12-27" and "stale_since" not in kept["z2"]
    assert kept["a"]["first_seen"] == "2026-11-01T00:00:00Z" and kept["a"]["last_seen"] == "2026-12-17T00:00:00Z"
    assert all(e["postings"] == 0 for e in raw["run"]["companies"])      # not counted as read
    assert lines == ["VENDOR DOWN: icims 3/3 failed since 2026-12-27, 2 postings kept"]


def test_stale_since_is_unchanged_on_later_runs_and_the_line_says_since():
    old = [job("c0", "a", stale_since="2026-12-18")]
    raw = raw_of(three())
    lines = []
    outage.keep_stale(raw, raw_of([], old), lines.append)
    assert raw["jobs"][0]["stale_since"] == "2026-12-18"
    assert lines == ["VENDOR DOWN: icims 3/3 failed since 2026-12-18, 1 postings kept"]


def test_postings_leave_after_14_days():
    old = [job("c0", "a", stale_since="2026-12-13"), job("c1", "b", stale_since="2026-12-12")]
    raw = raw_of(three())
    outage.keep_stale(raw, raw_of([], old))
    assert [j["id"] for j in raw["jobs"]] == ["a"]             # 14 days kept, 15 gone


def test_nothing_is_kept_when_the_vendor_reads_again():
    entries = three()
    entries[1] = entry("c1", status="ok", error=None, postings=1)
    raw = raw_of(entries, [job("c1", "new")])
    outage.keep_stale(raw, raw_of([], [job("c0", "a", stale_since="2026-12-18")]))
    assert [j["id"] for j in raw["jobs"]] == ["new"]


def test_partial_run_merge_keeps_stale_marks_of_companies_it_did_not_read():
    previous = raw_of(three(), [job("c0", "a", stale_since="2026-12-18"), job("o", "o1", ats="greenhouse")])
    fresh = raw_of([entry("o", ats="greenhouse", status="ok", error=None, postings=1)], [job("o", "o2", ats="greenhouse")])
    companies = [company("c0", "icims", "c0"),
                 company("o", "greenhouse", "o")]
    merged = run.merge_runs(previous, fresh, companies, readers={"icims": None, "greenhouse": None})
    stale = [j for j in merged["jobs"] if j["company_id"] == "c0"]
    assert [j.get("stale_since") for j in stale] == ["2026-12-18"]


def test_partial_run_that_fails_the_same_way_keeps_the_marked_postings():
    previous = raw_of(three(), [job("c0", "a", stale_since="2026-12-18")])
    fresh = raw_of([entry("c0")])
    companies = [company("c0", "icims", "c0")]
    merged = run.merge_runs(previous, fresh, companies, readers={"icims": None})
    assert [j["stale_since"] for j in merged["jobs"]] == ["2026-12-18"]
