"""Contract-engineering leads (PLAN.md decision 40): the facts that put a company on the Leads page.

A company is a lead when it shows any of three signals:
- contract: it has open contract engineering roles: an engineer's role whose own title says contract
  ("Manufacturing Engineer - Contract", "Contractor - Electrical Engineer", "Test Engineer (6-month contract)").
  Temporary and part-time work is not contract engineering (owner, 2026-12-08), so a title that says temp,
  temporary, temp-to-hire, part-time, seasonal, fixed-term or a leave cover does not count, and neither does a
  technician's role. The posting's employment type is not used: the collector files temporary, fixed-term and
  seasonal work as "contract" too. A title about contracts as a job ("Contract Performance Manager") is not
  contract work, nor is an internship, co-op or SkillBridge placement.
- stretched: it has at least STRETCHED_MIN_ROLES open technical roles, and they come to at least
  STRETCHED_PER_HEAD of its headcount.
- small: its headcount is at most SMALL_MAX and it is funded: at Series A or later, or with a raise found in
  the last FRESH_DAYS.

A headcount counts only when it is dated within FRESH_DAYS of the build; the page shows its date and
source. A raise dated only by year or month counts from the start of that year or month, so it is never
newer than it was. Nothing here is estimated: every figure is the registry's, with its source.

The page states these facts; it never guesses who would answer, and it names no person (decision 40).
"""
from __future__ import annotations

import re
from datetime import date, timedelta

LEAD_FUNCTIONS = ("engineering", "science", "technician", "project-program", "quality-compliance")
CONTRACT_TITLE = re.compile(r"\b(contract|contractor|contractors)\b", re.I)   # "contract-to-hire" too
ENGINEER_TITLE = re.compile(r"\bengineers?\b", re.I)   # an engineer's role; "Engineering Technician" is not one
# Temporary or part-time work, which is not contract engineering (owner, 2026-12-08).
NOT_CONTRACT_ENGINEERING = re.compile(
    r"\b(temp|temporary|part[- ]?time|seasonal|fixed[- ]term|per[- ]diem|maternity|cover|\d+[- ]month[- ]term)\b", re.I)
# Contracts as the work itself ("Contract Performance Manager"), or contract manufacturing as a business.
CONTRACTS_AS_A_JOB = re.compile(
    r"\bcontract(s|or|ors)?\s+(manager|mgr|management|mgmt|administrator|administration|specialist|analyst|negotiator|"
    r"coordinator|lead|director|officer|performance|compliance|pricing|review|onboarding|manufacturing)\b", re.I)
# Internships, co-ops and SkillBridge placements (a US military transition programme), marked contract by some boards.
INTERNSHIP = re.compile(r"\b(intern|interns|internship|co-?op|skillbridge)\b", re.I)
FRESH_DAYS = 548            # 18 months
STRETCHED_MIN_ROLES = 3
STRETCHED_PER_HEAD = 0.25   # open technical roles per person on staff
SMALL_MAX = 50
FUNDED_STAGES = ("series-a", "series-b", "series-c", "late")
CONTRACT_SHOWN = 5          # contract postings listed on a lead; the count covers them all
DISCIPLINES_KEPT = 8
SIGNALS = (("contract", "Posting contract engineering"), ("stretched", "Stretched team"), ("small", "Small but funded"))


def is_contract(job: dict) -> bool:
    """A contract engineering role: an engineer's role whose title says contract, and not temporary or part-time."""
    title = job["title"]
    if job["function"] not in LEAD_FUNCTIONS or job["employment"] == "part-time":
        return False
    if job.get("level") == "intern" or INTERNSHIP.search(title):
        return False   # some boards mark internships as contract work
    return (bool(CONTRACT_TITLE.search(title)) and bool(ENGINEER_TITLE.search(title))
            and not CONTRACTS_AS_A_JOB.search(title) and not NOT_CONTRACT_ENGINEERING.search(title))


def _day(text: str) -> date:
    """A registry date ("2025", "2025-03" or "2025-03-14") as its first day."""
    parts = [int(part) for part in text.split("-")]
    return date(parts[0], parts[1] if len(parts) > 1 else 1, parts[2] if len(parts) > 2 else 1)


def fresh_since(generated_at: str) -> date:
    return date.fromisoformat(generated_at[:10]) - timedelta(days=FRESH_DAYS)


def lead_facts(company: dict, roles: list[dict], generated_at: str) -> dict:
    """The lead fields for a company's companies.json record: empty when it shows no signal.

    `roles` are its open roles on the board (jobs). The fields:
    - lead: its signals, in SIGNALS order;
    - tech: its open technical roles (LEAD_FUNCTIONS);
    - ctr: {"n": contract roles, "roles": up to CONTRACT_SHOWN of them as {"t": title, "u": url}};
    - disc: its technical roles' disciplines with counts, most first, for ranking by a persona;
    - per_head: technical roles per person on staff, when the headcount counts;
    - raise: {"date", "type"} of its latest raise, when it is small and funded by it.
    """
    since = fresh_since(generated_at)
    tech = [job for job in roles if job["function"] in LEAD_FUNCTIONS]
    contract = [job for job in tech if is_contract(job)]
    count = company.get("headcount")
    staff = count["value"] if count and _day(count["as_of"]) >= since else None
    raised = company.get("last_raise")
    raised_lately = bool(raised) and _day(raised["date"]) >= since

    signals = []
    if contract:
        signals.append("contract")
    per_head = len(tech) / staff if staff else None
    if staff and len(tech) >= STRETCHED_MIN_ROLES and per_head >= STRETCHED_PER_HEAD:
        signals.append("stretched")
    small = bool(staff) and staff <= SMALL_MAX and (company.get("stage") in FUNDED_STAGES or raised_lately)
    if small:
        signals.append("small")
    if not signals:
        return {}

    facts: dict = {"lead": signals, "tech": len(tech)}
    if contract:
        facts["ctr"] = {"n": len(contract), "roles": [{"t": job["title"], "u": job["url"]} for job in contract[:CONTRACT_SHOWN]]}
    counts: dict[str, int] = {}
    for job in tech:
        for discipline in job["disciplines"]:
            counts[discipline] = counts.get(discipline, 0) + 1
    if counts:
        facts["disc"] = dict(sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:DISCIPLINES_KEPT])
    if per_head is not None and tech:
        facts["per_head"] = round(per_head, 2)
    if small and raised_lately:
        facts["raise"] = {"date": raised["date"], "type": raised["type"]}
    return facts
