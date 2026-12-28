"""The careers-page reader (ATS type 'other'), against small sites written for the tests."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest
from collect_helpers import company
from test_collect_probe import FakeSite

from pipeline.collect import careers
from pipeline.collect.fetch import Blocked, FetchError
from pipeline.collect.run import collect
from pipeline.collect.state import SeenState

NOW = datetime(2026, 11, 25, 16, 0, tzinfo=timezone.utc)
CAREERS = "https://acme.example.com/careers"
ROBOTS = "https://acme.example.com/robots.txt"
BODY = "<p>" + "You will design power electronics for grid batteries and test them in our lab. " * 5 + "</p>"


def context(**kwargs):
    return careers.Context(now=kwargs.pop("now", NOW), **kwargs)


def ld(**fields):
    import json
    return f'<script type="application/ld+json">{json.dumps({"@context": "https://schema.org", "@type": "JobPosting", **fields})}</script>'


def test_job_posting_blocks():
    page = ld(title="Controls Engineer", description="<p>" + "Build controls. " * 20 + "</p>",
              datePosted="2026-11-20", employmentType="FULL_TIME",
              jobLocation={"@type": "Place", "address": {"addressLocality": "Golden", "addressRegion": "CO", "addressCountry": "US"}},
              baseSalary={"currency": "USD", "value": {"minValue": 110000, "maxValue": 140000, "unitText": "YEAR"}})
    page += ld(title="Old Role", validThrough="2026-01-01", description="x")
    result = careers.read(CAREERS, FakeSite({CAREERS: page}), context())
    assert result.status == "ok" and len(result.drafts) == 1
    made = result.drafts[0]
    assert made["title"] == "Controls Engineer" and made["url"] == CAREERS
    assert made["posting_id"] == "careers#controls-engineer"
    assert made["locations"] == [{"text": "Golden, CO, US", "city": "Golden", "state": "CO", "country": "US"}]
    assert made["pay"] == {"min": 110000, "max": 140000, "currency": "USD", "period": "year", "basis": "feed"}
    assert made["employment"] == "full-time" and made["posted_date"] == "2026-11-20"


def test_plain_listing_reads_each_posting_page():
    site = FakeSite({
        CAREERS: '<a href="/careers/power-electronics-engineer">Power Electronics Engineer</a>'
                 '<a href="/careers/field-technician">Field Technician</a>'
                 '<a href="https://www.indeed.com/viewjob?jk=1">Indeed</a>',
        "https://acme.example.com/careers/power-electronics-engineer":
            "<html><title>Power Electronics Engineer | Acme</title><body><nav>Home About</nav><main>"
            "<h1>Power Electronics Engineer</h1><p>Location: Boulder, CO</p>" + BODY + "</main></body></html>",
    })
    result = careers.read(CAREERS, site, context())
    assert result.status == "partial" and "1 of 2 listed postings read" in result.note
    made = result.drafts[0]
    assert made["title"] == "Power Electronics Engineer"
    assert made["posting_id"] == "careers/power-electronics-engineer"
    assert made["locations"][0]["city"] == "Boulder" and "design power electronics" in made["description_text"]
    assert not any("indeed" in url for url in site.asked)


@pytest.mark.parametrize("page,status", [
    ('<a href="https://jobs.lever.co/acme">Open roles</a>', "ats-found"),
    ("<p>We have no open positions at this time.</p>", "none-open"),
    ('<div id="root"></div>', "unreadable"),
    ('<a href="/files/welder-job-description.pdf">Welder</a>', "unreadable"),
    ("<p>" + "We build heat pumps. " * 50 + "</p>", "unreadable"),
])
def test_outcomes_without_postings(page, status):
    result = careers.read(CAREERS, FakeSite({CAREERS: page}), context())
    assert result.status == status and result.drafts == []
    if status == "ats-found":
        assert result.note == "careers page links to lever:acme"


def test_a_careers_page_that_is_gone():
    assert careers.read(CAREERS, FakeSite({}), context()).status == "no-careers-page"


def test_a_bot_check_blocks_the_company():
    with pytest.raises(Blocked):
        careers.read(CAREERS, FakeSite({CAREERS: "<title>Just a moment...</title>"}), context())


def test_robots_disallow_means_a_weekly_read_with_postings_carried_between():
    page = ld(title="Controls Engineer", description="<p>" + "Build controls. " * 20 + "</p>")
    pages = {ROBOTS: "User-agent: *\nDisallow: /careers\n", CAREERS: page}
    shared = context()
    first = careers.read(CAREERS, FakeSite(pages), shared)
    assert first.status == "ok" and len(first.drafts) == 1
    assert first.note.startswith("robots.txt disallows the careers page: read on the 7-day schedule")
    # Two days later: not read, the postings are carried with their real time.
    site = FakeSite(pages)
    later = careers.read(CAREERS, site, careers.Context(sites=shared.sites, now=NOW + timedelta(days=2)))
    assert site.asked == [ROBOTS]
    assert later.status == "ok" and later.drafts == first.drafts and later.seen_at == "2026-11-25T16:00:00Z"
    assert "not read this run, 1 postings carried from 2026-11-25" in later.note
    # Eight days later: read again.
    site = FakeSite(pages)
    careers.read(CAREERS, site, careers.Context(sites=shared.sites, now=NOW + timedelta(days=8)))
    assert CAREERS in site.asked


def test_carried_postings_keep_their_last_seen(tmp_path):
    pages = {ROBOTS: "User-agent: *\nDisallow: /\n",
             CAREERS: ld(title="Controls Engineer", description="<p>" + "Build controls. " * 20 + "</p>")}
    shared = context()
    acme = {**company("acme", "other", CAREERS)}
    state = SeenState()
    collect([acme], FakeSite(pages), state, readers={"other": lambda b, f: careers.read(b, f, shared)},
            now=lambda: "2026-11-25T16:00:00Z")
    later = careers.Context(sites=shared.sites, now=NOW + timedelta(days=3))
    raw = collect([acme], FakeSite(pages), state, readers={"other": lambda b, f: careers.read(b, f, later)},
                  now=lambda: "2026-11-28T16:00:00Z")
    job = raw["jobs"][0]
    assert job["last_seen"] == "2026-11-25T16:00:00Z"
    assert raw["run"]["companies"][0]["status"] == "ok" and "carried" in raw["run"]["companies"][0]["error"]


LINKEDIN_JOB = "https://www.linkedin.com/jobs/view/4012345678"


def test_linkedin_jobs_the_careers_page_points_to_are_read():
    page = '<p>We post our openings on LinkedIn.</p><a href="https://www.linkedin.com/jobs/view/senior-engineer-at-acme-4012345678?trk=x">Senior Engineer</a>'
    job_page = ld(title="Senior Engineer", description="<p>" + "Design flywheels. " * 20 + "</p>",
                  datePosted="2026-11-18", jobLocation={"address": {"addressLocality": "Denver", "addressRegion": "CO", "addressCountry": "US"}})
    shared = context()
    result = careers.read(CAREERS, FakeSite({CAREERS: page, LINKEDIN_JOB: job_page}), shared)
    assert result.status == "ok" and len(result.drafts) == 1
    made = result.drafts[0]
    assert made["url"] == LINKEDIN_JOB and made["posting_id"] == "linkedin-4012345678"
    assert made["locations"][0]["city"] == "Denver"
    assert shared.linkedin_requests == 1


def test_leftover_single_postings_do_not_hide_the_linkedin_ones():
    # Electric Era's page: removed Gusto postings in the markup, the live ones on LinkedIn.
    old = '<a href="https://jobs.gusto.com/postings/acme-engineer-410cd0b1-e2d5-499e-8fb2-8d5549729024">Old</a>'
    page = old + f'<a href="{LINKEDIN_JOB}">See Job Posting</a>'
    job_page = ld(title="Senior Engineer", description="<p>" + "Design flywheels. " * 20 + "</p>",
                  datePosted="2026-11-18", jobLocation={"address": {"addressLocality": "Denver", "addressRegion": "CO", "addressCountry": "US"}})
    shared = context()
    result = careers.read(CAREERS, FakeSite({CAREERS: page, LINKEDIN_JOB: job_page}), context())
    assert [d["posting_id"] for d in result.drafts] == ["linkedin-4012345678"]
    # With no LinkedIn postings, or with a board named, the page still points at the system.
    assert careers.read(CAREERS, FakeSite({CAREERS: old}), context()).status == "ats-found"
    board = '<a href="https://jobs.gusto.com/boards/acme-inc-8973ec13-a465-433a-9a6e-9989f1f9682d">Jobs</a>'
    assert careers.read(CAREERS, FakeSite({CAREERS: board + page}), context()).status == "ats-found"


def test_teasers_give_way_to_the_linkedin_postings_they_link():
    other = "https://www.linkedin.com/jobs/view/4012345679"
    text = "We are looking for an engineer who will design our charging stations. " * 5
    page = (f'<h2>Open positions</h2><h3>Test Engineer</h3><p>{text}</p><a href="{LINKEDIN_JOB}">See Job Posting</a>'
            f'<h3>Electrical Engineer</h3><p>Own our sites.</p><a href="{other}">See Job Posting</a>')
    posting = lambda title: ld(title=title, description="<p>" + "Design chargers. " * 20 + "</p>", datePosted="2026-12-09",
                               jobLocation={"address": {"addressLocality": "Seattle", "addressRegion": "WA", "addressCountry": "US"}})
    result = careers.read(CAREERS, FakeSite({CAREERS: page, LINKEDIN_JOB: posting("Test Engineer"), other: posting("Electrical Engineer")}), context())
    assert [d["title"] for d in result.drafts] == ["Test Engineer", "Electrical Engineer"]
    # A sign-in wall stops LinkedIn for the run; the page's own text still stands, marked partial.
    shared = context()
    walled = FakeSite({CAREERS: page}, {LINKEDIN_JOB: "https://www.linkedin.com/authwall?trk=bf"})
    result = careers.read(CAREERS, walled, shared)
    assert result.status == "partial"
    assert [(d["title"], d["url"]) for d in result.drafts] == [("Test Engineer", LINKEDIN_JOB), ("Electrical Engineer", other)]
    assert "Own our sites." in result.drafts[1]["description_text"] and result.drafts[1]["pay"] is None
    assert shared.linkedin_blocked and other not in walled.asked


def test_a_linkedin_footer_icon_is_not_followed():
    page = "<p>" + "We build heat pumps. " * 50 + '</p><a href="https://www.linkedin.com/company/acme">LinkedIn</a>'
    site = FakeSite({CAREERS: page})
    assert careers.read(CAREERS, site, context()).status == "unreadable"
    assert not any("linkedin" in url for url in site.asked)


def test_a_linkedin_sign_in_wall_blocks_and_stops_linkedin_for_the_run():
    page = '<a href="https://www.linkedin.com/company/acme/jobs">See our jobs on LinkedIn</a>'
    site = FakeSite({CAREERS: page}, redirects={
        "https://www.linkedin.com/company/acme/jobs": "https://www.linkedin.com/authwall?trk=bf"})
    shared = context()
    with pytest.raises(Blocked, match="sign-in wall"):
        careers.read(CAREERS, site, shared)
    assert shared.linkedin_blocked
    other = FakeSite({CAREERS: page})
    result = careers.read(CAREERS, other, shared)
    assert result.status == "blocked" and "LinkedIn not asked" in result.note
    assert not any("linkedin" in url for url in other.asked)


def test_the_linkedin_cap():
    page = "".join(f'<a href="https://www.linkedin.com/jobs/view/{4012345600 + n}">Role {n}</a>' for n in range(5))
    pages = {CAREERS: page}
    for n in range(5):
        pages[f"https://www.linkedin.com/jobs/view/{4012345600 + n}"] = ld(title=f"Role {n}", description="<p>" + "x " * 150 + "</p>")
    shared = context(linkedin_requests=careers.LINKEDIN_CAP - 2)
    result = careers.read(CAREERS, FakeSite(pages), shared)
    assert result.status == "partial" and len(result.drafts) == 2 and "cap" in result.note


def test_run_statuses_reach_the_run_entry_and_hosts_are_kept_apart():
    gone = {**company("gone", "other", "https://gone.example.org/careers")}
    refusing = {**company("refusing", "other", "https://refusing.example.net/careers")}
    acme = {**company("acme", "other", CAREERS)}
    site = FakeSite({CAREERS: "<p>No current openings.</p>"},
                    failures={"https://refusing.example.net/robots.txt": Blocked("HTTP 429 from refusing.example.net")})
    raw = collect([refusing, gone, acme], site, SeenState(), now=lambda: "2026-11-25T16:00:00Z",
                  readers={"other": lambda b, f: careers.read(b, f, context())})
    statuses = {entry["company_id"]: entry["status"] for entry in raw["run"]["companies"]}
    # One site's 429 does not stop the others.
    assert statuses == {"refusing": "blocked", "gone": "no-careers-page", "acme": "none-open"}


def test_context_round_trip(tmp_path):
    path = tmp_path / "careers.json"
    saved = careers.Context(path=path, sites={"example.com": {"read_at": "2026-11-25T16:00:00Z", "drafts": []}})
    saved.save()
    assert careers.Context.load(path).sites == saved.sites


def test_found_in_the_first_live_run():
    # Big Blue: a JobPosting block with no address or identifier on each posting
    # page, and a standing "Any Position" invitation. Steelhead: a posting page
    # whose text is outside <main>.
    site = FakeSite({
        CAREERS: '<a href="/jobs/foundry-operator/">Foundry Operator</a><a href="/jobs/any-position/">Any Position</a>'
                 '<a href="/careers/production-technician">Production Technician</a>',
        "https://acme.example.com/jobs/foundry-operator/": ld(title="Foundry Operator", description=BODY, datePosted="2026-10-31T19:49:09-06:00"),
        "https://acme.example.com/jobs/any-position/": ld(title="Any Position", description=BODY),
        "https://acme.example.com/careers/production-technician":
            "<html><body><main><h1>Production Technician</h1></main><div class='content'>" + BODY + "</div></body></html>",
    })
    result = careers.read(CAREERS, site, context())
    assert result.status == "ok"
    by_title = {made["title"]: made for made in result.drafts}
    assert set(by_title) == {"Foundry Operator", "Production Technician"}
    assert by_title["Foundry Operator"]["posting_id"] == "jobs/foundry-operator"
    assert by_title["Foundry Operator"]["posted_date"] == "2026-10-31"
    assert "design power electronics" in by_title["Production Technician"]["description_text"]


# Patterns found on the 'unreadable' careers pages of the 2026-11-25 full run.

LONG = "<p>" + "You will build and test our charging trailers in the field and in the shop. " * 4 + "</p>"


def test_accordion_postings_written_on_the_careers_page():
    # L-Charge: <details><summary>Title<small>Place · Type</small></summary>...</details>
    page = ("<h3>Current open positions</h3><div data-jobs>"
            "<details><summary><span>Engine Mechanic<small>USA · Full-Time</small></span></summary><div>" + LONG + "</div></details>"
            "<details><summary><span>Field Service Technician<small>Corona, California · Full-Time</small></span></summary><div>" + LONG + "</div></details>"
            "</div>")
    result = careers.read(CAREERS, FakeSite({CAREERS: page}), context())
    assert result.status == "ok" and [d["title"] for d in result.drafts] == ["Engine Mechanic", "Field Service Technician"]
    second = result.drafts[1]
    assert second["employment"] == "full-time" and second["locations"][0]["city"] == "Corona"
    assert second["url"] == CAREERS and second["posting_id"] == "careers#field-service-technician"


def test_heading_postings_under_a_labelled_section():
    # Jupiter Volta: <section aria-label="Open roles"><article><h3>Title</h3><p>Place • Type</p>...
    page = ('<h2>Careers</h2><section aria-label="Open roles">'
            "<article><h3>Senior Mechanical Design Engineer</h3><p><span>Berkeley, CA</span> • <span>Full Time</span></p>" + LONG +
            '<a href="https://www.indeed.com/job/x">Apply Now</a></article>'
            "<article><h3>Our Values</h3>" + LONG + "</article></section>")
    result = careers.read(CAREERS, FakeSite({CAREERS: page}), context())
    assert [d["title"] for d in result.drafts] == ["Senior Mechanical Design Engineer"]     # "Our Values" is not a job
    made = result.drafts[0]
    assert made["url"] == CAREERS                                                          # never the Indeed link
    assert made["locations"][0]["city"] == "Berkeley" and made["employment"] == "full-time"


def test_a_team_heading_is_not_a_posting():
    page = "<h2>Open positions</h2><h3>Engineering</h3>" + LONG
    assert careers.read(CAREERS, FakeSite({CAREERS: page}), context()).status == "unreadable"


def test_posting_links_under_other_path_words_and_a_generic_first_heading():
    # Nuvation: /current-openings/<slug>/ whose page opens with <h1>Current Openings</h1>.
    site = FakeSite({
        CAREERS: '<a href="/current-openings/senior-electrical-designer/">Senior Electrical Designer</a>',
        "https://acme.example.com/current-openings/senior-electrical-designer/":
            "<html><title>Senior Electrical Designer - Acme</title><body><h1>Current Openings</h1>"
            "<h2>Senior Electrical Designer</h2>" + LONG + "</body></html>",
    })
    result = careers.read(CAREERS, site, context())
    assert result.status == "ok" and result.drafts[0]["title"] == "Senior Electrical Designer"


def test_successfactors_microdata_and_reading_on_past_an_unread_system():
    # QuantumScape: the careers site is SAP SuccessFactors, which has no reader; its
    # search page still lists the postings, and posting pages carry microdata.
    search = "https://acme.example.com/search/"
    posting = "https://acme.example.com/job/Senior-Applications-Engineer-Req-1588-CA-95110/1411772600/"
    site = FakeSite({
        search: '<script src="https://career41.sapsf.com/x.js"></script><a href="/job/Senior-Applications-Engineer-Req-1588-CA-95110/1411772600/">Senior Applications Engineer</a>',
        posting: ('<p>By continuing to use this website you agree to cookies.</p><h1><span class="joblayouttoken-label">Title: </span>'
                  '<span itemprop="title" data-careersite-propertyid="title">Senior Applications Engineer - Req 1588</span></h1>'
                  '<span class="jobGeoLocation">CA, US</span>'
                  '<span class="jobdescription" itemprop="description" data-careersite-propertyid="description">' + LONG + "</span>"
                  '<span data-careersite-propertyid="companyname">Acme</span>'),
    })
    result = careers.read(search, site, context())
    assert result.status == "ok"
    made = result.drafts[0]
    assert made["title"] == "Senior Applications Engineer - Req 1588"
    assert made["description_text"].startswith("You will build") and "cookies" not in made["description_text"]
    assert made["locations"] == [{"text": "CA, US", "state": "CA", "country": "US"}]


@pytest.mark.parametrize("page", [
    "<h2>Current Openings</h2><p>We don’t have any current openings, but please reach out.</p>" + LONG,
    "<p>Job openings will be posted on this page. Sign up below.</p>" + LONG,
    "<h2>Open Positions</h2><div>No items found.</div>" + LONG,
    "<h2>Open Positions</h2><p>Currently, our team is complete, but the future holds endless possibilities!</p>" + LONG,  # Iontra
    "<p>If job openings are listed below, click on the position. If no postings are listed, we are still interested.</p>" + LONG,  # Ampt
    # Magrathea: its Greenhouse board is retired (registry-fixes-34) but still embedded; the page's own words count.
    '<h2>Careers</h2><p>Next year we will hire new team members. Please contact us for interest in upcoming roles.</p>'
    '<script src="https://boards.greenhouse.io/embed/job_board/js?for=magrathea"></script>' + LONG,
])
def test_more_no_openings_notices(page):
    assert careers.read(CAREERS, FakeSite({CAREERS: page}), context()).status == "none-open"


# Prometheus Materials' careers page (2026-11-27), trimmed: an empty Elementor loop grid under its jobs heading.
EMPTY_LOOP = ('<h2 class="elementor-heading-title elementor-size-default">Available positions</h2>\t\t\t\t</div>\n'
              '<div class="elementor-element elementor-widget elementor-widget-loop-grid" data-widget_type="loop-grid.post">\n'
              '<div class="elementor-widget-container">\n<div class="e-loop-nothing-found-message">\n</div>\n</div>\n</div>\n'
              '<h2 class="elementor-heading-title elementor-size-default">Why Join Us?</h2>')


def test_an_empty_jobs_list_is_none_open():
    result = careers.read(CAREERS, FakeSite({CAREERS: EMPTY_LOOP + LONG}), context())
    assert result.status == "none-open" and result.note == "the 'Available positions' list is empty"
    # An empty loop grid under another heading (news, projects) says nothing about jobs.
    other = EMPTY_LOOP.replace("Available positions", "Recent projects")
    assert careers.read(CAREERS, FakeSite({CAREERS: other + LONG}), context()).status == "unreadable"
    # Nor does one that follows a later heading.
    later = EMPTY_LOOP.replace("</h2>\t\t\t\t</div>", "</h2><h3>Our projects</h3></div>", 1)
    assert later != EMPTY_LOOP
    assert careers.read(CAREERS, FakeSite({CAREERS: later + LONG}), context()).status == "unreadable"


def test_boards_the_probe_missed():
    from pipeline.collect.probe_careers import ats_links
    found = lambda page: [(s["type"], s["board"]) for s in ats_links(page)]
    assert found('<iframe src="https://ats.rippling.com/embed/enervenue-inc/jobs?s=x"></iframe>') == [("rippling", "enervenue-inc")]
    assert found('<div id="recruitee-careers"></div>') == [("recruitee", None)]
    # A Paylocity posting link names no board; the board is the company GUID.
    assert found('<a href="https://recruiting.paylocity.com/recruiting/jobs/Details/4612656/LineVision-Inc/Engineer">x</a>') == [("paylocity", None)]
    assert found('<a href="https://recruiting.paylocity.com/recruiting/jobs/All/e85e8980-8325-4e41-9404-be920804d97d/LineVision-Inc">x</a>') \
        == [("paylocity", "e85e8980-8325-4e41-9404-be920804d97d")]
    assert found('<script src="https://widget.gohire.io/widget/abc"></script>') == [("gohire", None)]


def test_a_retired_board_link_is_not_a_board():
    # Calysta's page still loads the JazzHR widget for a board that answers 410 Gone.
    page = '<script src="https://app.jazz.co/widgets/basic/create/calysta"></script><p>We have no open positions at this time.</p>'
    assert careers.read(CAREERS, FakeSite({CAREERS: page}), context()).status == "none-open"
    live = '<script src="https://app.jazz.co/widgets/basic/create/acme"></script>'
    assert careers.read(CAREERS, FakeSite({CAREERS: live}), context()).status == "ats-found"


# The two patterns built from the 2026-11-26 unreadable pages, and the false
# postings each had to be guarded against.

POSTING_TEXT = ("<p>We are looking for an engineer to design our process. Responsibilities: run the pilot line, "
                "write procedures and train operators. Qualifications: a degree in chemical engineering and "
                "3+ years of experience.</p>")
BIO_TEXT = ("<p>Jane joined us from a large utility, where she led finance for twelve years. She holds an MBA "
            "and serves on two boards. Outside work she sails and coaches youth soccer in her town.</p>")


def test_job_title_headings_without_an_openings_heading():
    page = "<h2>Careers</h2><h3>Senior Chemical/Process Engineer</h3>" + POSTING_TEXT
    result = careers.read(CAREERS, FakeSite({CAREERS: page}), context())
    assert result.status == "ok" and [d["title"] for d in result.drafts] == ["Senior Chemical/Process Engineer"]


@pytest.mark.parametrize("heading,text", [
    ("Chief Financial Officer", BIO_TEXT),                         # a leadership bio, not a posting
    ("Hear From Our Interns", POSTING_TEXT),                       # a section heading (Delta Star)
    ("Aquatherm Partner’s Program for Pool Pros", POSTING_TEXT),   # "partner" is not a job title
])
def test_headings_that_are_not_postings(heading, text):
    page = f"<h2>Careers</h2><h3>{heading}</h3>" + text
    assert careers.read(CAREERS, FakeSite({CAREERS: page}), context()).drafts == []


def test_heading_labels_and_tails_are_cut():
    page = ("<h2>Careers</h2><h3>Open Position: Electrical Engineer - Robotics</h3>" + POSTING_TEXT +
            "<h3>Software Engineer Job Description Location: Houston, TX</h3>" + POSTING_TEXT)
    drafts = careers.read(CAREERS, FakeSite({CAREERS: page}), context()).drafts
    assert [d["title"] for d in drafts] == ["Electrical Engineer - Robotics", "Software Engineer"]
    assert drafts[1]["locations"][0]["city"] == "Houston" and drafts[1]["locations"][0]["state"] == "TX"


def test_vacancy_paths_and_root_level_job_slugs():
    from pipeline.collect.probe_careers import posting_links
    page = ('<a href="/blog/vacancy/mechanical-designer/">Mechanical Designer</a>'      # NWL
            '<a href="/vacancy/test-engineer/">Test Engineer</a>'                        # AMSC
            '<a href="/open-roles-lab-manager">Lab Manager</a>'                          # Switch Bioworks
            '<a href="/vp-of-sales-au">VP of Sales, AU</a>'                              # Luminous Robotics
            '<a href="/enthermal-plus-fabricators/">LuxWall Certified Fabricator Fabricate Enthermal Plus glazing '
            'systems. Become a LuxWall certified fabricator</a>'                         # a product page
            '<a href="/partners">Engineering Partners</a>'                               # a section
            '<a href="/board-of-directors/">Board of Directors</a>')
    found = posting_links(page, "https://acme.example.com/careers", "example.com")
    assert [u.rsplit("/", 2)[-2] if u.endswith("/") else u.rsplit("/", 1)[-1] for u in found] == [
        "mechanical-designer", "test-engineer", "open-roles-lab-manager", "vp-of-sales-au"]


def test_an_aggregator_board_is_never_read():
    # Eqore's registry board had become Built In's job list.
    site = FakeSite({"https://www.builtinboston.com/jobs": "<h3>Product Design Engineer</h3>" + POSTING_TEXT})
    result = careers.read("https://www.builtinboston.com/jobs", site, context())
    assert result.status == "skipped" and "aggregator" in result.note and site.asked == []
    from pipeline.collect import run as run_module
    assert "aggregator" in run_module.board_problem(company("eqore", "other", "https://www.builtinboston.com/jobs"))


def test_a_posting_page_whose_first_heading_is_a_section():
    # Luminous Robotics: headings 'ABOUT LUMINOUS', 'THE ROLE'; the title is in <title>.
    page = ("<html><title>VP of Sales - AU &mdash; Luminous</title><body><h2>ABOUT LUMINOUS</h2><h2>THE ROLE</h2>"
            + POSTING_TEXT + "</body></html>")
    assert careers._page_title(page) == "VP of Sales - AU"


# A site that holds connections (deltaww.com, 2026-11-27): each request waited
# out the deadline, and a full run stalled on one company for 40 minutes.

TIMED_OUT = FetchError("timed out (ReadTimeout: no complete answer within 120s)")
LISTING = ('<a href="/careers/controls-engineer">Controls Engineer</a>'
           '<a href="/careers/test-technician">Test Technician</a>'
           '<a href="/careers/process-engineer">Process Engineer</a>')
POSTING = "<h1>{}</h1>" + POSTING_TEXT


def listing_site(failures=None):
    return FakeSite({CAREERS: LISTING,
                     "https://acme.example.com/careers/controls-engineer": POSTING.format("Controls Engineer"),
                     "https://acme.example.com/careers/test-technician": POSTING.format("Test Technician"),
                     "https://acme.example.com/careers/process-engineer": POSTING.format("Process Engineer")},
                    failures=failures)


def test_the_first_timeout_ends_a_companys_reading_and_keeps_what_it_has():
    site = listing_site({"https://acme.example.com/careers/test-technician": TIMED_OUT})
    result = careers.read(CAREERS, site, context())
    assert result.status == "partial" and [d["title"] for d in result.drafts] == ["Controls Engineer"]
    assert result.note.startswith("stopped after a timeout; 1 of 3 listed postings read")
    assert "https://acme.example.com/careers/process-engineer" not in site.asked      # nothing after the timeout


def test_a_company_has_a_time_budget():
    ticks = iter([0, 1, 2, 3, 700, 700, 700])
    site = listing_site()
    result = careers.read(CAREERS, site, context(clock=lambda: next(ticks)))
    assert result.status == "partial" and len(result.drafts) == 1
    assert result.note.startswith("stopped after the 600 s time budget")


def test_a_timeout_on_the_careers_page_itself_is_an_error_not_a_partial_read():
    site = FakeSite({}, failures={CAREERS: TIMED_OUT})
    with pytest.raises(FetchError, match="timed out"):
        careers.read(CAREERS, site, context())
    site = FakeSite({}, failures={ROBOTS: TIMED_OUT})
    result = careers.read(CAREERS, site, context())
    assert result.status == "error" and result.note == "stopped after a timeout; the careers page was not read"
    assert site.asked == [ROBOTS]
