"""Contract-engineering leads (PLAN.md decision 40): the signals in companies.json and the Leads page's order.

Synthetic companies and roles only; no real persona.
"""
from __future__ import annotations

import re

import pytest

from pipeline.io import ROOT
from pipeline.publish.leads import (CONTRACT_SHOWN, FRESH_DAYS, SIGNALS, fresh_since, is_contract, lead_facts)
from pipeline.publish.pagejs import PageScripts, script_block

BUILT = "2026-12-08T09:00:00Z"
RECENT = "2026-06-01"
OLD = "2024-01-01"


def job(n: int, title: str = "Mechanical Engineer", function: str = "engineering", employment: str = "full-time",
        disciplines: tuple[str, ...] = ("mechanical",)) -> dict:
    return {"id": f"j{n}", "title": title, "function": function, "employment": employment,
            "disciplines": list(disciplines), "url": f"https://jobs.example.com/{n}"}


def company(staff: int | None = None, as_of: str = RECENT, stage: str | None = None, raised: dict | None = None) -> dict:
    return {"id": "acme", "name": "Acme", "stage": stage, "last_raise": raised,
            "headcount": {"value": staff, "as_of": as_of, "source": "https://acme.example.com/about"} if staff else None}


@pytest.mark.parametrize("title,function,employment,expected", [
    # Contract engineering: an engineer's role whose own title says contract.
    ("Test Engineer (6-month contract)", "engineering", "full-time", True),
    ("Manufacturing Engineer - Contract", "engineering", "contract", True),
    ("Contractor - Thermal-Hydraulic Engineer", "engineering", "contract", True),
    ("Senior FPGA Verification Engineer (CONTRACT)", "engineering", "full-time", True),
    ("Controls Engineer (Contract-to-Hire)", "engineering", "unknown", True),
    # Temporary and part-time work is not contract engineering (owner, 2026-12-08).
    ("Electrical Engineer - Temp", "engineering", "unknown", False),
    ("Electronic Warfare Engineer (Temporary)", "engineering", "contract", False),
    ("Flight Software Engineer I (Temp-to-hire)", "engineering", "contract", False),
    ("DevOps Engineer (Contract, Part Time)", "engineering", "contract", False),
    ("Process Engineer (Contract)", "engineering", "part-time", False),
    ("Project Engineer (Fixed-Term Contract)", "engineering", "contract", False),
    ("Quality Engineer - Maternity Leave Cover (Contract)", "engineering", "contract", False),
    ("Facilities Technician - Temporary", "technician", "contract", False),
    # Not an engineer's role, though the title says contract.
    ("Lab Technician (Contractor)", "technician", "unknown", False),
    ("Production Technician - Second Shift - Contract", "technician", "contract", False),
    ("Technical Project Manager - Hardware (contract)", "project-program", "contract", False),
    # The board's "contract" label alone is not enough: the collector files temporary work under it.
    ("Mechanical Engineer", "engineering", "contract", False),
    ("Contracts Manager", "engineering", "full-time", False),
    ("Contract Administrator", "project-program", "full-time", False),
    ("Talent Coordinator (6 month contract)", "people-admin", "contract", False),   # not technical work
    ("Senior Power Consultant", "engineering", "full-time", False),
    ("Engineering Intern", "engineering", "contract", False),          # some boards mark internships as contract
    ("Test Engineering Co-op (Temporary)", "engineering", "unknown", False),
    ("Mission Ops Engineer - SkillBridge", "engineering", "contract", False),
    ("Sr. Contract Performance Manager", "project-program", "full-time", False),
    ("Contract Manufacturing Technician", "technician", "full-time", False),
    ("Contractor Onboarding Coordinator", "technician", "full-time", False),
    ("Contract Engineering Manager", "engineering", "full-time", False),   # an engineering manager, not an engineer
    ("Mechanical Engineer", "engineering", "full-time", False),
])
def test_contract_engineering_is_an_engineer_role_titled_contract_and_not_temporary(title, function, employment, expected):
    assert is_contract(job(1, title, function, employment)) is expected


def test_no_signal_gives_no_fields():
    assert lead_facts(company(staff=500), [job(1)], BUILT) == {}


def test_contract_postings_are_counted_and_a_few_listed():
    roles = [job(n, f"Test Engineer {n} (Contract)") for n in range(8)] + [job(99)]
    facts = lead_facts(company(), roles, BUILT)
    assert facts["lead"] == ["contract"]
    assert facts["ctr"]["n"] == 8 and len(facts["ctr"]["roles"]) == CONTRACT_SHOWN
    assert facts["ctr"]["roles"][0] == {"t": "Test Engineer 0 (Contract)", "u": "https://jobs.example.com/0"}
    assert facts["tech"] == 9 and facts["disc"] == {"mechanical": 9}
    assert "per_head" not in facts   # no headcount


def test_a_stretched_team_needs_three_roles_and_a_quarter_of_its_headcount():
    assert lead_facts(company(staff=12), [job(n) for n in range(3)], BUILT)["lead"] == ["stretched"]
    assert lead_facts(company(staff=12), [job(n) for n in range(3)], BUILT)["per_head"] == 0.25
    assert lead_facts(company(staff=13), [job(n) for n in range(3)], BUILT) == {}          # under a quarter
    assert lead_facts(company(staff=4), [job(n) for n in range(2)], BUILT) == {}           # only two roles
    assert lead_facts(company(staff=12, as_of=OLD), [job(n) for n in range(3)], BUILT) == {}   # headcount too old


def test_small_but_funded_by_stage_or_a_recent_raise():
    assert lead_facts(company(staff=20, stage="series-b"), [], BUILT)["lead"] == ["small"]
    assert lead_facts(company(staff=20, stage="seed"), [], BUILT) == {}
    raised = {"date": "2026-03", "type": "Seed", "source": "https://acme.example.com/news"}
    facts = lead_facts(company(staff=20, stage="seed", raised=raised), [], BUILT)
    assert facts["lead"] == ["small"] and facts["raise"] == {"date": "2026-03", "type": "Seed"}
    # a raise known only by year counts from 1 January, so 2025 is older than 18 months before 2026-12-08
    assert lead_facts(company(staff=20, raised={"date": "2025", "type": "Seed", "source": "x"}), [], BUILT) == {}
    assert lead_facts(company(staff=51, stage="series-b"), [], BUILT) == {}
    assert lead_facts(company(staff=20, stage="series-b", as_of=OLD), [], BUILT) == {}


def test_signals_come_in_order():
    roles = [job(n) for n in range(5)] + [job(9, "Engineer (Contract)")]
    assert lead_facts(company(staff=10, stage="series-a"), roles, BUILT)["lead"] == ["contract", "stretched", "small"]
    assert [key for key, _ in SIGNALS] == ["contract", "stretched", "small"]


def test_fresh_means_eighteen_months():
    assert FRESH_DAYS == 548
    assert fresh_since(BUILT).isoformat() == "2025-06-08"


# ---- The page ------------------------------------------------------------------------------------------

def lead(name, signals, ctr=0, per_head=None, disc=None, sectors=None, metros=None):
    record = {"id": name.lower(), "name": name, "lead": signals, "sectors": sectors or [], "metros": metros or [],
              "disc": disc or {}}
    if ctr:
        record["ctr"] = {"n": ctr, "roles": [{"t": "x", "u": "https://x.example.com"}]}
    if per_head is not None:
        record["per_head"] = per_head
    return record


PERSONA = {"persona_version": 0, "disciplines": ["power-electronics", "mechanical"], "domains": ["grid"],
           "locations": {"metros": ["denver", "sf-bay-area"], "remote": False},
           "preferences": {"sectors": ["energy-storage", "grid"]}, "exclude": {"sectors": ["oil-gas"], "companies": ["Shunned"]}}


@pytest.fixture(scope="module")
def js():
    with PageScripts("leads-rank") as scripts:
        yield scripts


def test_without_a_persona_contract_postings_come_first(js):
    leads = [lead("Small", ["small"]), lead("Stretched", ["stretched"], per_head=1.0), lead("One", ["contract"], ctr=1),
             lead("Many", ["contract"], ctr=6)]
    order = [row["lead"]["name"] for row in js.call("HiPotLeads.rank", leads, None, "fit")]
    assert order == ["Many", "One", "Stretched", "Small"]


def test_a_persona_ranks_by_discipline_then_sector_then_place(js):
    leads = [
        lead("Exact", ["small"], disc={"power-electronics": 2}, sectors=["energy-storage"], metros=["denver"]),
        lead("Second", ["contract"], ctr=9, disc={"mechanical": 5}, sectors=["grid"], metros=["sf-bay-area"]),
        lead("Elsewhere", ["contract"], ctr=9, disc={"software": 3}, sectors=["space"], metros=["boston"]),
        lead("Oil", ["contract"], ctr=9, disc={"power-electronics": 1}, sectors=["oil-gas"]),
        lead("Shunned", ["contract"], ctr=9, disc={"power-electronics": 1}),
    ]
    rows = js.call("HiPotLeads.rank", leads, PERSONA, "fit")
    assert [row["lead"]["name"] for row in rows] == ["Exact", "Second", "Elsewhere"]
    assert rows[0]["fit"]["score"] == 100
    assert rows[1]["fit"]["parts"] == {"disc": 45 * 0.85, "sector": 30 * 0.85, "place": 25 * 0.85}
    assert rows[2]["fit"]["score"] == 0


def test_with_no_preferred_sectors_a_known_one_still_counts(js):
    persona = dict(PERSONA, preferences={"sectors": []}, locations={"metros": [], "remote": True})
    known = js.call("HiPotLeads.fit", lead("A", ["small"], sectors=["grid"]), js.call("HiPotLeads.persona", persona))
    other = js.call("HiPotLeads.fit", lead("B", ["small"], sectors=["space"]), js.call("HiPotLeads.persona", persona))
    assert known["parts"]["sector"] == 20 and other["parts"]["sector"] == 15
    assert known["parts"]["place"] == 10   # open to remote work


def test_remote_ranked_among_the_metro_areas_counts_as_open_to_remote_and_pushes_later_ones_down(js):
    persona = js.call("HiPotLeads.persona", dict(PERSONA, locations={"metros": ["remote", "denver"], "remote": False}))
    assert persona["remote"] is True
    assert js.call("HiPotLeads.fit", lead("D", ["small"], metros=["denver"]), persona)["parts"]["place"] == 25 * 0.85


def test_the_weights_sum_to_one_hundred(js):
    assert sum(js.eval("HiPotLeads.WEIGHTS").values()) == 100


def test_the_ranking_block_is_pure():
    block = re.sub(r"/\*.*?\*/|//[^\n]*", "", script_block("leads-rank"), flags=re.S)
    for needle in ("fetch(", "Storage", "document", "window", "XMLHttpRequest", "innerHTML"):
        assert needle not in block, needle


def test_the_page_reads_only_companies_json_and_the_tabs_persona():
    page = (ROOT / "site" / "leads.html").read_text(encoding="utf-8")
    assert page.count("fetch(") == 1 and "var DATA_URL = 'data/companies.json';" in page
    assert "sessionStorage.getItem(PERSONA_KEY)" in page and "sessionStorage.setItem" not in page
    assert "localStorage.setItem" not in page and "innerHTML" not in page
    assert "var PERSONA_KEY = 'hipot-persona';" in page
    board = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    assert "var PERSONA_KEY = 'hipot-persona';" in board   # the same key the board keeps
