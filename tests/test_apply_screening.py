"""tools/apply_screening.py: rulings and fixes must be safe to apply again."""
from __future__ import annotations

import copy

from tools.apply_screening import STARTUP_IN_BY_RULE, fill_missing, rule_reason


def test_rule_reason_is_not_appended_twice():
    once = rule_reason("No headcount found; founded 2021.", "no figure")
    assert once.endswith(STARTUP_IN_BY_RULE["no figure"])
    assert rule_reason(once, "no figure") == once


def test_rule_reason_drops_the_scouts_placeholder():
    reason = rule_reason("132 people (Dealroom); founded 2013. Older than 10 years: owner to decide.", "age")
    assert "owner to decide" not in reason and reason.endswith(STARTUP_IN_BY_RULE["age"])


def test_fill_missing_never_overwrites_and_is_repeatable():
    company = {"id": "x", "hq": "Boulder, CO", "founded": None, "stage": None, "headcount": None, "notes": None}
    fix = {"id": "x", "hq": {"value": "Denver, CO"}, "founded": {"value": 2019}, "stage": {"value": "seed"},
           "headcount": {"value": 40, "as_of": "undated", "source": "Example profile"}}
    fill_missing(company, fix)
    assert company["hq"] == "Boulder, CO"                 # existing value kept
    assert company["founded"] == 2019 and company["stage"] == "seed"
    assert company["headcount"]["value"] == 40 and len(company["headcount"]["as_of"]) == 10
    again = copy.deepcopy(company)
    fill_missing(again, fix)
    assert again == company


from tools.apply_screening import startup_test  # noqa: E402


def company(**fields):
    base = {"id": "x", "stage": "series-b", "founded": 2020, "headcount": None, "parent": None,
            "last_raise": None, "ipo_year": None}
    base.update(fields)
    return base


def test_startup_test_cap_and_tolerance():
    assert startup_test(company(headcount={"value": 3900, "as_of": "2026-01-01", "source": "s"}))[0] == "in"
    assert startup_test(company(headcount={"value": 4800, "as_of": "2026-01-01", "source": "s"}))[0] == "in"
    assert startup_test(company(headcount={"value": 5200, "as_of": "2026-01-01", "source": "s"}))[0] == "out"


def test_startup_test_independence():
    assert startup_test(company(parent="Alphabet"))[0] == "out"
    # A subsidiary label without a known owner does not exclude on its own.
    assert startup_test(company(stage="subsidiary"))[0] == "in"


def test_startup_test_growth_signs():
    assert startup_test(company(founded=2015))[0] == "in"                         # founded within 15 years
    old = dict(founded=1990, stage="public")
    assert startup_test(company(**old))[0] == "out"
    assert startup_test(company(**old, ipo_year=2024))[0] == "in"                  # public under 5 years
    assert startup_test(company(**old, last_raise={"date": "2025-03", "type": "Series F", "source": "s"}))[0] == "in"
    assert startup_test(company(founded=1990, stage="late"))[0] == "in"            # venture-backed, round unchecked
    assert startup_test(company(founded=1990, stage=None))[0] == "out"
    assert startup_test(company(founded=None))[0] == "in"


from tools.apply_screening import parent_is_large  # noqa: E402


def test_parent_counts_only_when_large():
    assert parent_is_large("Volkswagen Group 682,724 (2024 average)")
    assert not parent_is_large("EQT AB 1,160 (2021, Wikipedia infobox)")
    assert not parent_is_large("not found; American Securities is a PE firm")
    assert not parent_is_large(None)
    nexamp = company(founded=2007, stage="late")
    fill_missing(nexamp, {"id": "x", "parent": "Mitsubishi Corporation", "parent_headcount": "63,037 consolidated"})
    assert startup_test(nexamp)[0] == "out"
    solv = company(founded=2008, stage="public", ipo_year=2026)
    fill_missing(solv, {"id": "x", "parent": "American Securities (private equity)", "parent_headcount": "not found"})
    assert solv["parent"] is None and startup_test(solv)[0] == "in"


def test_share_sales_by_public_companies_are_not_growth_funding():
    sale = {"date": "2026-09", "type": "at-the-market offering", "source": "s"}
    assert startup_test(company(founded=1992, stage="public", last_raise=sale))[0] == "out"
    private = {"date": "2023-06", "type": "growth equity (follow-on minority investment)", "source": "s"}
    assert startup_test(company(founded=2001, stage="late", last_raise=private))[0] == "in"


def test_founded_fifteen_years_ago_still_counts():
    assert startup_test(company(founded=2011, stage="public"))[0] == "in"
    assert startup_test(company(founded=2010, stage="public"))[0] == "out"


from tools.apply_screening import apply_probe  # noqa: E402


def test_probe_fills_careers_page_and_unknown_board_only():
    found = {"company_id": "x", "careers_url": "https://example.com/careers", "outcome": "ats-found",
             "ats": [{"type": "paylocity", "board": "abc", "readable": True}]}
    unknown = {"id": "x", "careers_url": None, "ats": {"type": "unknown", "board": None}, "read": "manual", "notes": None}
    apply_probe(unknown, found)
    assert unknown["ats"] == {"type": "paylocity", "board": "abc"} and unknown["read"] == "auto"
    assert unknown["careers_url"] == "https://example.com/careers"
    again = copy.deepcopy(unknown)
    apply_probe(again, found)
    assert again == unknown
    known = {"id": "x", "careers_url": None, "ats": {"type": "greenhouse", "board": "x"}, "read": "auto", "notes": None}
    apply_probe(known, found)
    assert known["ats"] == {"type": "greenhouse", "board": "x"}       # a known board is never replaced


def test_a_checked_no_board_fix_clears_a_wrong_careers_page_and_holds_off_probes():
    from tools.apply_screening import board_fixed, replace_board
    fix = {"id": "voluna", "ats": {"type": "unknown", "board": None}, "read": "none", "careers_url": None,
           "source": "The registry's board was an investor's careers page."}
    company = {"id": "voluna", "careers_url": "https://investor.example/careers",
               "ats": {"type": "other", "board": "https://investor.example/careers"}, "read": "auto", "notes": None}
    replace_board(company, fix)
    assert company["ats"] == {"type": "unknown", "board": None} and company["careers_url"] is None
    assert board_fixed([fix, {"id": "x", "kind": "website"}]) == {"voluna"}


def test_categories_are_set_by_a_fix_with_a_reason_and_make_a_company_listed():
    from tools.apply_screening import categorize
    from tools.validate import company_categories, is_listed
    company = {"id": "kodiak", "climate": {"tier": "out"}, "notes": None}
    assert not is_listed(company)
    categorize(company, {"id": "kodiak", "kind": "categories", "categories": ["autonomy-robotics"]})   # no reason: ignored
    assert "categories" not in company
    categorize(company, {"id": "kodiak", "kind": "categories", "categories": ["autonomy-robotics", "clean-tech"],
                         "reason": "Autonomous trucks."})
    assert company["categories"] == ["autonomy-robotics"]                 # clean tech is never written
    assert is_listed(company) and company_categories(company) == ["autonomy-robotics"]
    clean = {"climate": {"tier": "core"}, "categories": ["autonomy-robotics"]}
    assert company_categories(clean) == ["clean-tech", "autonomy-robotics"]
    categorize(company, {"id": "kodiak", "kind": "categories", "categories": [], "reason": "Not adjacent after all."})
    assert "categories" not in company and not is_listed(company)


from pipeline.io import ROOT, load_yaml  # noqa: E402

COMPANIES_FOR_OFFICES = next(c for c in load_yaml(ROOT / "companies.yml")["companies"] if c["id"] == "optigrid")


def test_offices_are_set_by_a_fix_and_validate():
    from tools.apply_screening import set_offices
    from tools.validate import schema_errors, schema_registry
    registry, schemas = schema_registry()
    company = copy.deepcopy(COMPANIES_FOR_OFFICES)
    set_offices(company, {"id": company["id"], "kind": "offices", "offices": [
        {"place": "Longmont, CO", "kind": "office", "source": "owner, 2026-11-29"},
        {"place": "Nowhere", "source": None}]})                      # no source: dropped
    assert company["offices"] == [{"place": "Longmont, CO", "kind": "office", "source": "owner, 2026-11-29"}]
    assert schema_errors(company, schemas["company.schema.json"], registry) == []
    set_offices(company, {"id": company["id"], "kind": "offices", "offices": []})
    assert "offices" not in company


def test_divisions_are_set_by_a_fix_and_validate():
    # Decision 38: the full list each time; an empty list clears them.
    from tools.apply_screening import set_divisions
    from tools.validate import schema_errors, schema_registry
    from tests.tag.test_division import DIVISIONS
    registry, schemas = schema_registry()
    company = copy.deepcopy(COMPANIES_FOR_OFFICES)
    set_divisions(company, {"id": company["id"], "kind": "divisions", "divisions": DIVISIONS + [{"name": "no id"}]})
    assert [d["id"] for d in company["divisions"]] == ["gas-power", "wind", "grid"]
    assert schema_errors(company, schemas["company.schema.json"], registry) == []
    set_divisions(company, {"id": company["id"], "kind": "offices", "divisions": []})   # another kind: untouched
    assert len(company["divisions"]) == 3
    set_divisions(company, {"id": company["id"], "kind": "divisions", "divisions": []})
    assert "divisions" not in company


def test_an_hq_fix_needs_a_source():
    from tools.apply_screening import set_hq
    company = {"id": "denso", "hq": "Japan", "notes": None}
    set_hq(company, {"id": "denso", "kind": "hq", "hq": "Southfield, MI"})                 # no source: ignored
    assert company["hq"] == "Japan"
    set_hq(company, {"id": "denso", "kind": "hq", "hq": "Southfield, MI", "source": "https://example.com/about"})
    assert company["hq"] == "Southfield, MI" and "HQ corrected" in company["notes"]
    # fill_missing runs on every fix first, and must leave a kind: hq fix (plain string) alone.
    fill_missing(company, {"id": "denso", "kind": "hq", "hq": "Southfield, MI", "source": "x"})


def test_probe_skips_a_board_a_registry_fix_found_retired():
    found = {"company_id": "kiverdi", "careers_url": None, "outcome": "ats-found",
             "ats": [{"type": "bamboohr", "board": "kiverdi", "readable": True}]}
    company = {"id": "kiverdi", "careers_url": None, "ats": {"type": "unknown", "board": None}, "read": "none", "notes": None}
    apply_probe(company, found)
    assert company["ats"] == {"type": "unknown", "board": None} and company["read"] == "none"


from tools.apply_screening import listing_year  # noqa: E402


def test_listing_year_from_the_scouts_wording():
    assert listing_year("97 employees; listed via SPAC in 2022, under five years.") == 2022
    assert listing_year("listed 2022 or 2023 (sources differ)") == 2022     # the stricter reading
    assert listing_year("Large public company.") is None
    assert listing_year("founded 2011; raised a Series B in 2024") is None  # a raise is not a listing


from tools.apply_screening import retier  # noqa: E402


def test_retier_needs_a_named_ruling():
    company = {"climate": {"tier": "out", "reason": "Recycling; pending ruling.", "basis": "agent", "approved": False},
               "sectors": [], "notes": None}
    retier(company, {"climate": {"tier": "enabling", "reason": "Recycles textiles."}})      # no ruling: ignored
    assert company["climate"]["tier"] == "out"
    retier(company, {"climate": {"tier": "enabling", "reason": "Recycles textiles."}, "sectors": ["recycling"],
                     "ruling": "decision 13"})
    assert company["climate"]["tier"] == "enabling" and company["sectors"] == ["recycling"]
    assert "decision 13" in company["notes"]


def test_probe_sends_a_readable_careers_page_to_the_careers_reader():
    company = {"id": "x", "careers_url": None, "ats": {"type": "unknown", "board": None}, "read": "none", "notes": None}
    apply_probe(company, {"company_id": "x", "careers_url": "https://example.com/careers", "outcome": "ok", "ats": []})
    assert company["ats"] == {"type": "other", "board": "https://example.com/careers"} and company["read"] == "auto"
    dead = {"id": "y", "careers_url": None, "ats": {"type": "unknown", "board": None}, "read": "none", "notes": None}
    apply_probe(dead, {"company_id": "y", "careers_url": None, "outcome": "no-careers-page", "ats": []})
    assert dead["ats"]["type"] == "unknown" and dead["read"] == "none"


from tools.apply_screening import replace_board  # noqa: E402


def test_a_sourced_board_replaces_the_registry_board():
    company = {"ats": {"type": "workday", "board": "fluenceenergy"}, "read": "manual", "careers_url": None}
    replace_board(company, {"ats": {"type": "workday", "board": "fluenceenergy.wd12/fluenceenergy-jobs"},
                            "read": "manual", "source": "checked 2026-11-25"})
    assert company["ats"]["board"] == "fluenceenergy.wd12/fluenceenergy-jobs" and company["read"] == "auto"
    retired = {"ats": {"type": "bamboohr", "board": "amberkinetics"}, "read": "auto", "careers_url": None}
    replace_board(retired, {"ats": {"type": "unknown", "board": None}, "read": "none", "source": "redirects"})
    assert retired["ats"]["type"] == "unknown" and retired["read"] == "none"
    unsourced = {"ats": {"type": "lever", "board": "x"}, "read": "auto", "careers_url": None}
    replace_board(unsourced, {"ats": {"type": "unknown", "board": None}})
    assert unsourced["ats"]["type"] == "lever"


def test_reason_only_fix_changes_the_reason_not_the_tier():
    company = {"climate": {"tier": "enabling", "reason": "Old product.", "basis": "agent", "approved": False},
               "sectors": ["ev"], "notes": None}
    retier(company, {"kind": "reason-only", "climate": {"tier": "out", "reason": "New product."}})
    assert company["climate"]["tier"] == "enabling" and company["climate"]["reason"] == "New product."


from tools.apply_screening import new_website  # noqa: E402


def test_website_fix_sets_the_current_site_or_notes_its_absence():
    company = {"website": "https://old.example", "notes": None}
    new_website(company, {"kind": "website", "website": {"was": "https://old.example", "now": "https://new.example"}})
    assert company["website"] == "https://new.example"
    gone = {"website": "https://old.example", "notes": None}
    new_website(gone, {"kind": "website", "website": {"was": "https://old.example", "now": None}})
    assert gone["website"] == "https://old.example" and "No current website" in gone["notes"]


from tools.apply_screening import clear_facts  # noqa: E402

COPIED = {"value": 10, "as_of": "2026-01-01", "source": "MSHA via a third-party copy"}


def clearing(**extra):
    fix = {"id": "x", "kind": "clear-facts", "ruling": "decision 29", "reason": "Read only from a copy.",
           "clear": ["headcount"], "was": {"headcount": dict(COPIED)},
           "notes_remove": ["MSHA lists 10 employees.", "runs a pit (MSHA 123);"]}
    fix.update(extra)
    return fix


def test_clear_facts_empties_the_field_and_removes_the_sentences_once():
    company = {"id": "x", "headcount": dict(COPIED), "founded": 1990, "stage": None,
               "notes": "Gravel supplier. MSHA lists 10 employees. Flags: runs a pit (MSHA 123); sells sand."}
    assert clear_facts(company, clearing()) == []
    assert company["headcount"] is None
    assert company["notes"].startswith("Gravel supplier. Flags: sells sand. Facts taken out under owner decision 29 (")
    again = copy.deepcopy(company)
    assert clear_facts(again, clearing()) == [] and again == company      # repeatable, and silent the second time
    quarry = {"id": "x", "notes": "Runs quarries ('FOB at five quarries'; Sparta, NJ quarry on MSHA); HQ inferred."}
    clear_facts(quarry, clearing(clear=[], notes_remove=["; Sparta, NJ quarry on MSHA"]))
    assert quarry["notes"].startswith("Runs quarries ('FOB at five quarries'); HQ inferred. Facts taken out")


def test_clear_facts_keeps_a_fact_found_later_and_needs_a_ruling_and_the_old_value():
    better = {"value": 12, "as_of": "2026-06-01", "source": "Company site"}
    company = {"id": "x", "headcount": dict(better), "notes": "MSHA lists 10 employees."}
    clear_facts(company, clearing(notes_remove=[]))
    assert company["headcount"] == better                                 # no longer the copied value: kept
    untouched = {"id": "x", "headcount": dict(COPIED), "notes": None}
    clear_facts(untouched, clearing(ruling=None))
    assert untouched["headcount"] == COPIED                               # no ruling: nothing happens
    problems = clear_facts(untouched, clearing(was={}, notes_remove=["Not in the notes."]))
    assert untouched["headcount"] == COPIED and len(problems) == 2


def test_a_ruling_that_is_not_an_owner_decision_is_named_as_itself():
    company = {"id": "x", "notes": "New owner not found."}
    clear_facts(company, clearing(clear=[], ruling="supervisor, 2026-12-04 (sourced name fix)",
                                  notes_remove=["New owner not found."]))
    assert company["notes"].startswith("Facts taken out under supervisor, 2026-12-04 (sourced name fix) (")


from tools.apply_screening import rename  # noqa: E402


def test_a_name_fix_keeps_the_id_and_needs_the_old_name_and_a_source():
    fix = {"id": "teijin", "kind": "name", "name": "CSP", "was": "Teijin Automotive Technologies",
           "source": "Business Wire, 2025-07-10", "note": "Renamed CSP effective 2025-07-01."}
    company = {"id": "teijin", "name": "Teijin Automotive Technologies", "notes": None}
    rename(company, fix)
    assert company["id"] == "teijin" and company["name"] == "CSP"
    assert company["notes"] == "Renamed from Teijin Automotive Technologies: Renamed CSP effective 2025-07-01."
    again = copy.deepcopy(company)
    rename(again, fix)
    assert again == company                                              # repeatable
    other = {"id": "teijin", "name": "CSP Group", "notes": None}
    rename(other, fix)
    assert other == {"id": "teijin", "name": "CSP Group", "notes": None}  # the name moved on: left alone
    unsourced = {"id": "teijin", "name": "Teijin Automotive Technologies", "notes": None}
    rename(unsourced, {**fix, "source": None})
    assert unsourced["name"] == "Teijin Automotive Technologies"


def test_clear_facts_runs_after_a_fix_that_would_fill_the_field_again():
    import inspect
    from tools import apply_screening
    source = inspect.getsource(apply_screening.main)
    assert source.index("fill_missing(") < source.index("clear_facts(") < source.index("startup_test(company)")


import pytest  # noqa: E402

from tools.apply_screening import drop_yielded_categories  # noqa: E402


@pytest.mark.parametrize("held,kept", [
    (["aerospace-space", "autonomy-robotics", "defense"], ["aerospace-space", "defense"]),
    (["autonomy-robotics", "defense"], ["defense"]),
    (["aerospace-space", "autonomy-robotics"], ["aerospace-space"]),
    (["advanced-manufacturing", "autonomy-robotics"], ["advanced-manufacturing", "autonomy-robotics"]),
    (["autonomy-robotics"], ["autonomy-robotics"]),
])
def test_autonomy_gives_way_to_aerospace_and_defense(held, kept):
    company = {"id": "x", "categories": list(held)}
    assert drop_yielded_categories(company) == (held != kept)
    assert company["categories"] == kept
    assert drop_yielded_categories(company) is False          # applying again changes nothing


from tools.apply_screening import clear_out_tier_sectors  # noqa: E402


@pytest.mark.parametrize("tier,sectors,kept", [
    ("out", ["buildings"], []),
    ("out", [], []),
    ("core", ["solar"], ["solar"]),
    ("enabling", ["components"], ["components"]),
])
def test_out_tier_companies_have_no_sectors(tier, sectors, kept):
    company = {"id": "x", "climate": {"tier": tier}, "sectors": list(sectors)}
    assert clear_out_tier_sectors(company) == (sectors != kept)
    assert company["sectors"] == kept


def test_sectors_are_cleared_after_owner_rulings():
    import inspect
    from tools import apply_screening
    source = inspect.getsource(apply_screening.main)
    assert source.index("apply_ruling(") < source.index("clear_out_tier_sectors(") < source.index("schema_errors(")


def test_yielded_categories_are_dropped_after_every_categories_fix():
    import inspect
    from tools import apply_screening
    source = inspect.getsource(apply_screening.main)
    assert source.index("categorize(") < source.index("apply_probe(") < source.index("drop_yielded_categories(")


def test_a_duplicate_fix_drops_the_second_entry_and_can_run_again():
    from tools.apply_screening import merge_duplicates
    companies = {"fab2": {"id": "fab2"}, "fab2-atomic-semi": {"id": "fab2-atomic-semi"}}
    fix = {"id": "fab2-atomic-semi", "kind": "duplicate", "duplicate_of": "fab2", "source": "s"}
    assert merge_duplicates(companies, [{**fix, "source": None}]) == []          # not without a source
    assert merge_duplicates(companies, [fix]) == ["fab2-atomic-semi"] and list(companies) == ["fab2"]
    assert merge_duplicates(companies, [fix]) == [] and list(companies) == ["fab2"]
    for wrong in ("gone", "fab2-atomic-semi"):
        with pytest.raises(SystemExit):
            merge_duplicates(companies, [{**fix, "duplicate_of": wrong}])
