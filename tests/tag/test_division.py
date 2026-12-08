"""Divisions of a large company (decision 38): which one a posting belongs to, and the checks around them."""
from __future__ import annotations

import copy

import pytest

from pipeline.tag.division import Divisions, registry_divisions
from pipeline.tag.tagger import tag_file
from tools.validate import check_divisions, check_jobs, division_categories, registry_division_ids

DIVISIONS = [
    {"id": "gas-power", "name": "Gas Power", "main": True, "sectors": [], "categories": ["oil-gas"], "tier": "out",
     "reason": "Gas turbines.", "words": ["Gas Power", "gas turbine", "gas turbines"], "places": ["Greenville, SC"], "source": "test"},
    {"id": "wind", "name": "Wind", "sectors": ["wind"], "tier": "core", "reason": "Wind turbines.",
     "words": ["Onshore Wind", "Offshore Wind", "wind turbine"], "places": ["Pensacola, FL"], "source": "test"},
    {"id": "grid", "name": "Grid Solutions", "sectors": ["grid"], "tier": "enabling", "reason": "Grid equipment.",
     "words": ["Grid Solutions", "HVDC", "substation"], "source": "test"},
]


def raw(title, text="", city=None, state=None):
    locations = [{"text": f"{city}, {state}", "city": city, "state": state, "country": "US"}] if city else []
    return {"title": title, "description_text": text, "locations": locations}


@pytest.mark.parametrize("posting,expected", [
    (raw("HVDC Controls Engineer", "Join our Gas Power team."), ("grid", "title")),
    (raw("Controls Engineer", "Join the Onshore Wind business. We also work with Grid Solutions."), ("wind", "text")),
    (raw("Controls Engineer", "Our grid solutions team builds substations."), ("grid", "text")),   # any case, whole words
    (raw("Controls Engineer", "Substations everywhere."), ("gas-power", "main")),                   # "substation" is not "Substations"
    (raw("Machinist", "", "Pensacola", "FL"), ("wind", "place")),
    (raw("Machinist", "", "Albany", "NY"), ("gas-power", "main")),
    (raw("Gas Power and Onshore Wind liaison"), ("gas-power", "title")),                             # the earliest words win
])
def test_a_posting_goes_to_the_division_its_words_name_first(posting, expected):
    assert Divisions(DIVISIONS).assign(posting) == expected


def test_the_tagger_tags_only_companies_with_divisions():
    def posting(company, title):
        return {"id": f"x:{company}:{title}", "company_id": company, "title": title, "url": "https://example.com/1",
                "source": {"ats": "other", "board": None, "posting_id": None, "read": "auto"}, "locations": [], "metros": [],
                "workplace": "unknown", "employment": "full-time", "pay": None, "posted_date": None,
                "first_seen": "2026-12-08T00:00:00Z", "last_seen": "2026-12-08T00:00:00Z", "department": None,
                "description_text": "Join the Offshore Wind team."}
    registry = {"companies": [{"id": "big", "divisions": DIVISIONS}, {"id": "small"}]}
    jobs_file, report = tag_file({"jobs": [posting("big", "Engineer"), posting("small", "Engineer")]},
                                 divisions=registry_divisions(registry))
    big, small = jobs_file["jobs"]
    assert big["division"] == "wind" and big["tagging"]["division_by"] == "text"
    assert "division" not in small and "division_by" not in small["tagging"]
    assert report["records"][0]["division"] == "wind" and report["records"][1]["division"] is None
    assert registry_division_ids(registry) == {"big": {"gas-power", "wind", "grid"}}


def test_a_job_division_must_be_one_of_its_companys():
    taxonomy = {"functions": [{"id": "engineering"}], "disciplines": [], "levels": [], "metros": []}
    job = {"id": "a", "company_id": "big", "function": "engineering", "disciplines": [], "metros": [], "level": None,
           "pay": None, "division": "solar"}
    problems = check_jobs({"jobs": [job]}, taxonomy, {"big"}, {"big": {"wind"}})
    assert problems == ["job a: division 'solar' is not one of big's divisions"]
    assert check_jobs({"jobs": [dict(job, division="wind")]}, taxonomy, {"big"}, {"big": {"wind"}}) == []


SECTORS, CATEGORIES = {"wind", "grid", "fission"}, {"oil-gas", "aerospace-space", "defense", "autonomy-robotics"}


def test_division_checks():
    company = {"id": "big", "divisions": copy.deepcopy(DIVISIONS)}
    assert check_divisions(company, SECTORS, CATEGORIES) == []
    bad = copy.deepcopy(company)
    bad["divisions"][1]["main"] = True                       # two mains
    bad["divisions"][0]["sectors"] = ["wind"]                 # an out tier with a sector
    bad["divisions"][2]["sectors"] = ["tidal"]                # an unknown sector
    bad["divisions"][2]["words"] = []                         # nothing marks it
    problems = check_divisions(bad, SECTORS, CATEGORIES)
    assert any("exactly one division must be main" in p for p in problems)
    assert any("division gas-power: tier is out, so it has no clean-tech sectors" in p for p in problems)
    assert any("division grid: unknown sector 'tidal'" in p for p in problems)
    assert any("division grid: no words or places mark its roles" in p for p in problems)
    unlisted = copy.deepcopy(company)
    unlisted["divisions"][0]["categories"] = []
    assert any("an out-tier division needs a category" in p for p in check_divisions(unlisted, SECTORS, CATEGORIES))


def test_division_categories_put_clean_tech_first():
    assert division_categories(DIVISIONS[0]) == ["oil-gas"]
    assert division_categories(DIVISIONS[1]) == ["clean-tech"]
