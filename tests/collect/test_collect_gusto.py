"""The Gusto reader, a page's own SuccessFactors listing (Gillig), and the careers-page request cap (Amca).

The markup is cut from pages recorded on 2026-12-28; the companies and texts are made up."""
from __future__ import annotations

import pytest
from collect_helpers import company

from pipeline.collect import careers, gusto, normalize
from pipeline.collect.fetch import Blocked, FetchError
from pipeline.collect.probe_careers import ats_links
from pipeline.collect.run import READERS, board_problem

BOARD = "acme-inc-8973ec13-a465-433a-9a6e-9989f1f9682d"
ONE, TWO = "20c85df9-b731-4fb6-872d-a8c932fa02da", "c021fb14-e436-408b-a808-d12aabbf01f1"


def card(slug, title, place, kind="Full time"):
    return (f'<li><a class="block" href="/postings/{slug}"><div><h3 class="text-lg">{title}</h3>'
            f'<p class="flex"><svg><path d="M1"/></svg> {place} </br> </p><p> {kind} </p></div></a></li>')


LIST = ("<h1>Open Positions</h1><ul>" + card(f"acme-inc-controls-engineer-{ONE}", "Controls &amp; Test Engineer", "Saint Paul, MN")
        + card(f"acme-inc-licensing-{TWO}", "Licensing Engineer", "Remote", "Part time") + "</ul>")
POST = ('<h1><span>Controls</span><a href="/postings/x/applicants/new">Apply</a></h1> <div class="mt-8"><div><p>Build test rigs.</p>'
        '<p>Salary starts at $130,000/year</p></div></div><div class="block text-center"><a>Apply again</a></div><div id="footer">Privacy</div>')


class Site:
    def __init__(self, pages):
        self.pages, self.asked, self.requests = pages, [], 0

    def get_page(self, url, stay_within, max_redirects=2, max_bytes=1_000_000):
        self.asked.append(url)
        self.requests += 1
        assert stay_within(url), f"left the site: {url}"
        answer = self.pages.get(url, FetchError("HTTP 404: no page"))
        if isinstance(answer, Exception):
            raise answer
        return url, answer


def test_gusto_reads_the_board_and_each_posting():
    post = f"https://jobs.gusto.com/postings/acme-inc-controls-engineer-{ONE}"
    site = Site({f"https://jobs.gusto.com/boards/{BOARD}": LIST, post: POST})
    first, second = READERS["gusto"](BOARD, site)
    assert first["posting_id"] == ONE and first["url"] == post and first["title"] == "Controls & Test Engineer"
    assert first["locations"][0]["city"] == "Saint Paul" and first["employment"] == "full-time" and first["pay"] is None
    assert "Build test rigs." in first["description_text"] and "$130,000" in first["description_text"]
    assert "Apply" not in first["description_text"] and "Privacy" not in first["description_text"]
    # Its page failed: the posting stays, from the board, without a description.
    assert second["employment"] == "part-time" and second["locations"][0]["text"] == "Remote" and second["description_text"] == ""


def test_gusto_stops_when_refused_and_never_calls_an_unknown_page_empty():
    address = f"https://jobs.gusto.com/boards/{BOARD}"
    with pytest.raises(Blocked):
        gusto.read(BOARD, Site({address: Blocked("HTTP 403 from jobs.gusto.com")}))
    post = f"https://jobs.gusto.com/postings/acme-inc-controls-engineer-{ONE}"
    site = Site({address: LIST, post: Blocked("HTTP 429 from jobs.gusto.com")})
    with pytest.raises(Blocked):
        gusto.read(BOARD, site)
    assert len(site.asked) == 2                                  # nothing more is asked after a refusal
    result = gusto.read(BOARD, Site({address: "<h1>Something else</h1>"}))
    assert isinstance(result, normalize.ReadResult) and result.status == "unreadable"


def test_gusto_boards_are_recognised_and_checked():
    assert ats_links(f'<a href="https://jobs.gusto.com/boards/{BOARD}">Jobs</a>') == [{"type": "gusto", "board": BOARD, "readable": True}]
    assert board_problem(company("acme", "gusto", BOARD)) is None
    assert board_problem(company("acme", "gusto", f"https://jobs.gusto.com/boards/{BOARD}"))


def requisition(number, title, place):
    return (f'<div class="job-post"><a href="https://career8.successfactors.com/sfcareer/jobreqcareer?jobId={number}&#038;company=acme">'
            f'<p class="job-title">{title}</p> <p class="job-location">{place}</p></a></div>')


def test_a_pages_own_successfactors_list_is_read_without_asking_that_host():
    page = ('<a href="https://career8.successfactors.com/sfcareer/jobreqcareer?jobId=597&company=acme"><span class="menu-item-text">'
            '<span class="menu-text">Join the Talent Community</span></span></a>'
            '<a href="https://job-boards.greenhouse.io/gillig">Old board</a>'        # retired, still linked
            + requisition(749, "Customer Advocate", "CA - Livermore") + requisition(666, "Field Engineer", "Tennessee - Remote"))
    site = Site({"https://acme.com/careers": page})
    result = careers.read("https://acme.com/careers", site)
    assert result.status == "ok" and [d["title"] for d in result.drafts] == ["Customer Advocate", "Field Engineer"]
    first = result.drafts[0]
    assert first["posting_id"] == "749" and first["url"].endswith("jobId=749&company=acme") and first["description_text"] == ""
    assert (first["locations"][0]["city"], first["locations"][0]["state"]) == ("Livermore", "CA")
    assert not any("successfactors" in url for url in site.asked)


def test_a_careers_page_with_more_postings_than_the_old_cap_is_read_whole():
    posts = {f"https://acme.com/careers/test-engineer-{n}": f"<title>x</title><main><h1>Test Engineer {n}</h1><p>{'You will test packs. ' * 20}</p></main>"
             for n in range(33)}
    listing = "<h1>Open roles</h1>" + "".join(f'<a href="{url}">Test Engineer {url.rsplit("-", 1)[1]}</a>' for url in posts)
    result = careers.read("https://acme.com/careers", Site({"https://acme.com/careers": listing, **posts}))
    assert result.status == "ok" and len(result.drafts) == 33
