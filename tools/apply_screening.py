"""Apply the company scout's screening and the owner's rulings to companies.yml.

Inputs
  companies.yml                          the registry as it stands
  data/screening/seed-review.yml         the scout's checks of the seed companies
  data/screening/proposals-*.yml         the scout's new companies, every file
  data/screening/registry-fixes-*.yml    facts the registry lacks (filled, never overwritten), and
                                         `kind: clear-facts` fixes that take out facts an owner decision
                                         rules out (applied after every other fix; see clear_facts)
  data/screening/careers-probe-*.yml     careers addresses and job boards found by the collector
  OWNER_RULINGS below                    the owner's answers to decisions-needed.md

Outputs
  companies.yml                          updated in place
  data/screening/applied-latest.md       what the last run changed, company by company

Re-running gives the same result. Order of precedence: owner rulings, then the
scout's checked facts, then what the registry already held.

    uv run python -m tools.apply_screening
"""
from __future__ import annotations

import copy
import re
import sys
from collections import Counter

from pipeline.io import ROOT, dump_yaml, load_yaml
from pipeline.collect.run import READERS as COLLECTOR_READERS
from tools.validate import check_companies, is_listed, schema_errors, schema_registry, yielded_categories

REGISTRY = ROOT / "companies.yml"
REVIEW = ROOT / "data" / "screening" / "seed-review.yml"
SCREENING = ROOT / "data" / "screening"
PROPOSAL_FILES = "proposals-*.yml"        # proposals-01.yml, proposals-02-colorado.yml, ...
FIX_FILES = "registry-fixes-*.yml"        # facts for companies already in the registry
PROBE_FILES = "careers-probe-*.yml"       # the collector's careers-page probes
LOG = SCREENING / "applied-latest.md"     # applied-01.md keeps the first run's log
HEADCOUNT_LINE, BORDERLINE = 4000, 5000   # agreed 2026-11-24: 4,000 people, about 25 percent tolerance
VENTURE_STAGES = {"pre-seed", "seed", "series-a", "series-b", "series-c", "late"}
READABLE = set(COLLECTOR_READERS)   # systems the collector reads with no switch needed
TODAY = "2026-11-24"
YEAR = int(TODAY[:4])

HEADER = """\
# HiPot company registry.
#
# A company's roles are listed only when climate.tier is core or enabling AND
# startup.status is in.
#
# climate.basis: 'agent' = checked against real sources by the company scout
# (data/screening/); 'provisional' = a first pass from general knowledge, not yet
# checked. climate.approved stays false until the owner approves each company.
# Owner rulings of 2026-11-24 are applied by tools/apply_screening.py; the change
# log is data/screening/applied-01.md.
#
# Edited by the supervisor. New companies arrive as proposals in data/screening/.

"""

# Owner's answers to data/screening/decisions-needed.md, 2026-11-24, in his words:
#   A1 Electric aviation. A2 Not ideal but include for now. A3 Defense business is
#   fine so long as it isn't their primary or only business. A4 Archer is OK to
#   include. A5 Purely autonomous cars out; transit-oriented EVs in (Glydways in,
#   Parallel Systems in). A6 Include for now. A6b Mining out. A7 Exclude for now.
#   A8 Include. B1 Years is a guide, not a hard rule. B2 If borderline, include.
#   B3 If no figure is available, include.
STARTUP_IN_BY_RULE = {
    "age": "Older than 10 years but well under 1,000 people; age is a guide, not a rule (owner, 2026-11-24).",
    "no figure": "No headcount figure found; included under the owner's rule for missing figures (2026-11-24).",
    "near-line": "Near the 1,000-person line; borderline companies are included (owner, 2026-11-24).",
}
# Each entry: the question it settles, and the fields it sets.
OWNER_RULINGS: dict[str, dict] = {
    # A1: drone delivery is electric aviation.
    "zipline": {"q": "A1", "tier": "enabling", "sectors": ["electric-aviation"],
                "reason": "Battery-electric delivery aircraft for retail, restaurant and hospital deliveries, replacing car and van trips."},
    "wing": {"q": "A1", "tier": "enabling", "sectors": ["electric-aviation"]},
    # A2, as revised by the owner later on 2026-11-24: "Data center companies of any
    # kind" are out, "exceptions for energy sector companies that interact with data
    # center folks". So energy companies (generation, storage, grid equipment) that
    # sell to data centers stay in; equipment, cooling and computing made for data
    # centers, and companies that build or run them, are out. Fossil-fuelled
    # products (Arbor, Hyliion, Scale Microgrids) and compute (Crusoe) stay out.
    "veir": {"q": "A2", "tier": "core", "sectors": ["grid"],
             "reason": "High-temperature superconducting power cables that move electricity with far lower losses; first product serves AI data centers."},
    "amperesand": {"q": "A2", "tier": "enabling", "sectors": ["grid", "components"],
                   "reason": "Silicon-carbide solid-state transformers for grid and data-center power conversion."},
    "atomic-machines": {"q": "A2", "tier": "out", "sectors": ["components"],
                        "reason": "Relays and switches made first for AI data-center power systems; data-center equipment is out."},
    "spinor-energy": {"q": "A2", "tier": "core", "sectors": ["energy-storage"],
                      "reason": "Superconducting magnetic energy storage, aimed first at AI data centers."},
    "karman-industries": {"q": "A2", "tier": "out", "sectors": ["industrial-heat"],
                          "reason": "Heat pumps now aimed at data-center cooling; data-center equipment is out."},
    "panthalassa": {"q": "A2", "tier": "out", "sectors": ["distributed-generation"],
                    "reason": "Wave-powered ocean nodes whose stated product is on-board computing; computing is out."},
    "on-energy": {"q": "A2", "tier": "enabling", "sectors": ["energy-storage"], "basis": "provisional",
                  "reason": "Battery storage and power systems for data centers and industrial sites."},
    # Data-center equipment, found by the Milestone 3 spot check (2026-11-25): both
    # companies moved into data-center products after their records were written.
    "amber-semiconductor": {"q": "A2", "tier": "out",
                            "reason": "Power-management chips mounted on AI server boards for data centers; data-center equipment is out."},
    "boston-materials": {"q": "A2", "tier": "out",
                         "reason": "Thermal interface material for AI and data-center chips; data-center equipment is out."},
    # Methane monitoring (owner, 2026-11-25: "Methane monitoring should be excluded").
    # Leak detection and measurement sold to oil and gas is out; companies that
    # capture, destroy or prevent methane (landfill gas, oxidizers, compressors,
    # cattle feed) are not monitoring and stay in.
    "earthview": {"q": "A9", "tier": "out",
                  "reason": "Methane leak detection and measurement, mainly for oil and gas; methane monitoring is out."},
    "longpath-technologies": {"q": "A9", "tier": "out",
                              "reason": "Methane leak detection and measurement, mainly for oil and gas; methane monitoring is out."},
    "project-canary": {"q": "A9", "tier": "out",
                       "reason": "Methane leak detection and measurement, mainly for oil and gas; methane monitoring is out."},
    "trellisense": {"q": "A9", "tier": "out",
                    "reason": "Methane leak detection and measurement, mainly for oil and gas; methane monitoring is out."},
    # A3: defense as a side business is fine; as the main business it is out.
    "antares": {"q": "A3", "tier": "out",
                "reason": "Factory-built nuclear microreactors whose main customers so far are the US military; defense as the main business is out."},
    "h3x-technologies": {"q": "A3", "tier": "out",
                         "reason": "Electric motor drives; the company says defense is its current focus, and defense as the main business is out."},
    # A4: Archer is included despite its headcount.
    "archer": {"q": "A4", "startup": "in",
               "startup_reason": "About 1,160 full-time employees (2025 Form 10-K); included by owner decision despite the 1,000-person line (2026-11-24)."},
    # A5: autonomous transit and freight on guideways or rail are in.
    "glydways": {"q": "A5", "tier": "enabling", "sectors": ["electric-mobility"],
                 "reason": "Small autonomous electric pods on dedicated guideways, sold to transit agencies to replace car trips."},
    "parallel-systems": {"q": "A5", "tier": "enabling", "sectors": ["electric-mobility"],
                         "reason": "Autonomous battery-electric rail cars that move freight containers on existing track instead of diesel trucks."},
    # A6: robots built only to deploy solar are in for now.
    "built-robotics": {"q": "A6", "tier": "enabling", "sectors": ["solar"],
                       "reason": "Autonomous pile-driving machines that speed up building solar farms."},
    "charge-robotics": {"q": "A6", "tier": "enabling", "sectors": ["solar"],
                        "reason": "Robots that assemble and install solar modules on utility-scale plants."},
    "cosmic-robotics": {"q": "A6", "tier": "enabling", "sectors": ["solar"],
                        "reason": "Robots that install solar modules on utility-scale plants."},
    # A6b: mine operators are out.
    "mariana-minerals": {"q": "A6b", "tier": "out",
                         "reason": "Operates mines and refineries for copper, lithium and nickel; mine operation is out."},
    # A6b, extended 2026-11-25: survey and exploration equipment for mining is out too.
    "voluna": {"q": "A6b", "tier": "out",
               "reason": "Drone- and rover-mounted neutron tools for mineral exploration; mining survey equipment is out."},
    # A7: Mainspring is excluded for now.
    "mainspring-energy": {"q": "A7", "tier": "out",
                          "reason": "Linear generators that mostly run on natural gas or biogas today; excluded for now."},
    # A8: SENS is included.
    "stored-energy-systems-sens": {"q": "A8", "tier": "enabling", "sectors": ["grid", "components"],
                                   "reason": "DC power systems, chargers and controls for utilities, switchgear and backup power."},
}


def headcount_from_review(entry: dict) -> dict | None:
    head = entry.get("headcount") or {}
    if head.get("value") is None:
        return None
    as_of = str(head.get("as_of") or "")
    source = head.get("source") or "unknown source"
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", as_of):
        source += f" (undated; read {TODAY})"
        as_of = TODAY
    if head.get("url"):
        source += f" {head['url']}"
    return {"value": int(head["value"]), "as_of": as_of, "source": source}


def apply_review(company: dict, entry: dict) -> None:
    proposed = entry.get("proposed") or {}
    if proposed.get("tier"):
        company["climate"].update(tier=proposed["tier"], reason=proposed.get("reason"), basis="agent")
    if proposed.get("sectors") is not None:
        company["sectors"] = proposed["sectors"]
    if proposed.get("startup"):
        company["startup"] = {"status": proposed["startup"], "reason": proposed.get("startup_reason")}
    for field in ("hq", "stage", "founded"):
        if entry.get(field) is not None:
            company[field] = entry[field]
    if entry.get("headcount") is not None:
        company["headcount"] = headcount_from_review(entry) or company.get("headcount")
    board = entry.get("board") or {}
    if board.get("confirmed") and board.get("ats"):
        company["ats"] = {"type": board["ats"], "board": board.get("token")}
        company["read"] = "auto" if board["ats"] in READABLE else "manual"
    company["notes"] = f"Checked by the company scout on {TODAY}; facts and sources in data/screening/seed-review.yml."


def parent_is_large(text) -> bool:
    """True when the owner's headcount (the first figure in the scout's note) is
    at or above the cap. No figure counts as small: investment firms."""
    if isinstance(text, int):
        return text >= HEADCOUNT_LINE
    found = re.search(r"\d[\d,]*", str(text or ""))
    return bool(found) and int(found.group().replace(",", "")) >= HEADCOUNT_LINE


SHARE_SALE = re.compile(r"at-the-market|\bATM\b|registered direct|follow-on|secondary|shelf", re.I)


def categorize(company: dict, fix: dict) -> None:
    """Set the company's adjacent categories (decision 23): `kind: categories` with the
    full list (empty to clear) and a one-line `reason`. Clean tech is never written here;
    it follows from the climate tier."""
    if fix.get("kind") != "categories" or not isinstance(fix.get("categories"), list) or not fix.get("reason"):
        return
    wanted = sorted({c for c in fix["categories"] if c != "clean-tech"})
    if wanted:
        company["categories"] = wanted
    else:
        company.pop("categories", None)
    note = f"Categories (decision 23): {fix['reason']}"
    if wanted and note not in (company.get("notes") or ""):
        company["notes"] = f"{company.get('notes') or ''} {note}".strip()


def drop_yielded_categories(company: dict) -> bool:
    """Drop a category that gives way to another the company carries (decision 35: Aerospace
    and space or Defense wins over Autonomy and robotics). True when something was dropped."""
    held = company.get("categories") or []
    gone = yielded_categories(held)
    if gone:
        company["categories"] = [c for c in held if c not in gone]
    return bool(gone)


def clear_out_tier_sectors(company: dict) -> bool:
    """Decision 36: sectors are clean-tech sectors, so a company whose climate tier is out has
    none (it is listed by its categories). True when some were cleared."""
    if company["climate"]["tier"] == "out" and company["sectors"]:
        company["sectors"] = []
        return True
    return False


def set_hq(company: dict, fix: dict) -> None:
    """Correct a company's HQ: `kind: hq`, `hq: "City, ST"` and a `source`. For an HQ that
    is wrong or only a country ("Japan" for a US subsidiary based in Southfield, MI)."""
    if fix.get("kind") != "hq" or not fix.get("hq") or not fix.get("source"):
        return
    company["hq"] = fix["hq"]
    note = f"HQ corrected to {fix['hq']} ({fix['source']})."
    if note not in (company.get("notes") or ""):
        company["notes"] = f"{company.get('notes') or ''} {note}".strip()


def set_offices(company: dict, fix: dict) -> None:
    """A company's other sites (decision 28): `kind: offices` with the full list of
    {place, kind, source}. An empty list clears them."""
    if fix.get("kind") != "offices" or not isinstance(fix.get("offices"), list):
        return
    offices = [o for o in fix["offices"] if isinstance(o, dict) and o.get("place") and o.get("source")]
    if offices:
        company["offices"] = [{k: o[k] for k in ("place", "kind", "source") if o.get(k) is not None} for o in offices]
    else:
        company.pop("offices", None)


DIVISION_FIELDS = ("id", "name", "main", "sectors", "categories", "tier", "reason", "words", "places", "source")


def set_divisions(company: dict, fix: dict) -> None:
    """A large company's divisions (decision 38): `kind: divisions` with the full list, each with
    id, name, sectors, categories, tier, reason, the words that mark its postings, optional places,
    and a source; one is `main: true`, for roles whose division cannot be told. An empty list
    clears them. tools.validate checks the rest."""
    if fix.get("kind") != "divisions" or not isinstance(fix.get("divisions"), list):
        return
    divisions = [d for d in fix["divisions"] if isinstance(d, dict) and d.get("id") and d.get("name")]
    if divisions:
        company["divisions"] = [{k: d[k] for k in DIVISION_FIELDS if d.get(k) is not None} for d in divisions]
    else:
        company.pop("divisions", None)


def fill_missing(company: dict, fix: dict) -> None:
    """Fill hq, founded, stage and headcount where the registry has none."""
    for field in ("hq", "founded", "stage"):
        raw = fix.get(field)
        value = raw.get("value") if isinstance(raw, dict) else None   # a kind: hq fix carries a plain string
        if fix.get("kind") == "hq":
            continue
        if company.get(field) is None and value is not None:
            company[field] = value
    newer = headcount_from_review(fix) if (fix.get("headcount") or {}).get("value") is not None else None
    if newer and (company.get("headcount") is None or newer["as_of"] > company["headcount"]["as_of"]):
        company["headcount"] = newer
    # Startup-definition facts (registry-fixes-03 onward). An owner makes a company
    # not independent only when the owner itself is at or above the cap; a company
    # owned by an investment firm or a small company counts as independent.
    if fix.get("parent") and company.get("parent") is None:
        parent = fix["parent"].get("value") if isinstance(fix["parent"], dict) else fix["parent"]
        if parent_is_large(fix.get("parent_headcount")):
            company["parent"] = parent
        else:
            note = f"Owned by {parent}; counted as independent (owner under {HEADCOUNT_LINE:,} people or an investment firm)."
            if note not in (company.get("notes") or ""):
                company["notes"] = f"{company.get('notes') or ''} {note}".strip()
    raise_ = fix.get("last_raise")
    if raise_ and company.get("last_raise") is None and raise_.get("date"):
        company["last_raise"] = {"date": str(raise_["date"]), "type": raise_.get("type") or "equity round",
                                 "source": raise_.get("source") or "registry-fixes"}
    ipo = fix.get("ipo_year")
    ipo = ipo.get("value") if isinstance(ipo, dict) else ipo
    if ipo and company.get("ipo_year") is None:
        company["ipo_year"] = int(ipo)
    note = "Missing facts filled from data/screening/registry-fixes."
    if any(fix.get(f) for f in ("hq", "founded", "stage", "headcount", "parent", "last_raise", "ipo_year")) \
            and note not in (company.get("notes") or ""):
        company["notes"] = f"{company.get('notes') or ''} {note}".strip()


def startup_test(company: dict) -> tuple[str, str]:
    """The startup definition agreed on 2026-11-24 (PLAN.md section 9, item 10).

    Independent; under 4,000 people with about 25 percent tolerance (in when no
    figure exists); and at least one growth sign: founded within 15 years, an
    equity raise within 5 years, or public for under 5 years. Where the facts
    for the growth sign are missing, a private venture-stage company is given
    the benefit of the doubt and a public one is not.
    """
    head = company.get("headcount") or {}
    count = head.get("value")
    size = f"{count:,} people ({head.get('source')}, {head.get('as_of')})" if count else "no headcount figure found"
    if company.get("parent"):
        return "out", f"Part of {company['parent']}; not independent."
    if count and count > BORDERLINE:
        return "out", f"{size}: over the 4,000-person line."
    signs = []
    founded, stage = company.get("founded"), company.get("stage")
    if founded and founded >= YEAR - 15:          # "within the last 15 years" includes the boundary year
        signs.append(f"founded {founded}")
    raise_ = company.get("last_raise")
    # A share sale by a company that is already public is not startup funding.
    five_years_ago = f"{YEAR - 5}{TODAY[4:7]}"          # compared by year and month
    already_public = company.get("stage") == "public" or company.get("ipo_year")
    if raise_ and str(raise_["date"])[:7] >= five_years_ago[:len(str(raise_["date"])[:7])] \
            and not (already_public and SHARE_SALE.search(raise_["type"])):
        signs.append(f"{raise_['type']} in {str(raise_['date'])[:4]}")
    ipo = company.get("ipo_year")
    if ipo and ipo > YEAR - 5:
        signs.append(f"public since {ipo}")
    owner = "owner not yet checked" if stage == "subsidiary" else "independent"
    if signs:
        return "in", f"{owner.capitalize()}; {size}; growth sign: {', '.join(signs)}."
    if founded is None:
        return "in", f"{owner.capitalize()}; {size}; founding year not found, so included."
    if stage in VENTURE_STAGES and not raise_:
        return "in", (f"{owner.capitalize()}; {size}; founded {founded} but venture-backed ({stage}); "
                      f"latest round not yet checked, so included.")
    return "out", f"{owner.capitalize()}; {size}; founded {founded}, with no equity raise in 5 years or recent listing found."


LISTED = re.compile(r"\b(?:listed|went public|IPO|SPAC)\b[^.;]*?\b((?:19|20)\d\d)\b", re.I)


def listing_year(reason: str | None) -> int | None:
    """The year a public company listed, from the scout's wording ("listed via
    SPAC in 2022", "listed 2022 or 2023"): the first year named, the earlier
    and so stricter reading when sources differ."""
    found = LISTED.search(reason or "")
    return int(found.group(1)) if found else None


def new_website(company: dict, fix: dict) -> None:
    """A company's current website, as the scout checked it (kind: website).
    `now: null` means no current site was found: the old one is kept and a note
    says so, since an unreachable site is not proof the company has closed."""
    if fix.get("kind") != "website" or not isinstance(fix.get("website"), dict):
        return
    now = fix["website"].get("now")
    if now:
        company["website"] = now
    else:
        note = "No current website found (registry-fixes); the company may have closed or renamed."
        if note not in (company.get("notes") or ""):
            company["notes"] = f"{company.get('notes') or ''} {note}".strip()


def replace_board(company: dict, fix: dict) -> None:
    """A job board the scout checked, with its source: it replaces the registry's
    board (boards move and retire). Reading is automatic when the collector has
    a reader for that system, otherwise as the fix says."""
    ats = fix.get("ats")
    if not (isinstance(ats, dict) and ats.get("type") and fix.get("source")):
        return
    company["ats"] = {"type": ats["type"], "board": ats.get("board")}
    company["read"] = "auto" if ats["type"] in READABLE and ats.get("board") else (fix.get("read") or "none")
    if fix.get("careers_url") and not company.get("careers_url"):
        company["careers_url"] = fix["careers_url"]
    # A checked "no board, no careers page" clears an address that was wrong
    # (Voluna's pointed at its investor's careers page).
    if "careers_url" in fix and fix["careers_url"] is None and ats["type"] == "unknown":
        company["careers_url"] = None


def board_fixed(fixes: list[dict]) -> set[str]:
    """Companies whose board a sourced registry fix set: a later probe does not
    override what a person or the scout checked by hand."""
    return {f["id"] for f in fixes if isinstance(f.get("ats"), dict) and f["ats"].get("type") and f.get("source")}


def rename(company: dict, fix: dict) -> None:
    """A company's new name (`kind: name`, first used in registry-fixes-42: Teijin Automotive Technologies is CSP
    again). The id never changes, since job ids and My Roles depend on it. It needs `was`, the name the registry
    holds now, a `source` and a `note`; the name changes only while the registry still holds `was`."""
    if fix.get("kind") != "name" or not (fix.get("name") and fix.get("was") and fix.get("source") and fix.get("note")):
        return
    if company["name"] == fix["was"]:
        company["name"] = fix["name"]
    note = f"Renamed from {fix['was']}: {fix['note']}"
    if company["name"] == fix["name"] and note not in (company.get("notes") or ""):
        company["notes"] = f"{company.get('notes') or ''} {note}".strip()


CLEARABLE_NULL = ("hq", "founded", "stage", "headcount")   # kept in the registry as null
CLEARABLE_GONE = ("last_raise", "ipo_year", "parent")      # left out of the registry when unknown


def clear_facts(company: dict, fix: dict) -> list[str]:
    """Take out facts an owner decision rules out (`kind: clear-facts`, first used for decision 29 in
    registry-fixes-39). It needs a `ruling` and a `reason`, and holds:
      - `clear`: fields to empty. `was` must give each one's current value: a field is cleared only
        while it still holds that value, so a fact found later from a good source stays;
      - `notes_remove`: sentences or parts of the notes, given verbatim, to delete.
    Fixes are applied again on every run, and an earlier fix or the seed review can fill a cleared
    field again, so main() runs this after every other fix; the startup reason is then recomputed.
    Returns what it could not do (a field without its `was`, a sentence not found), for the log."""
    if fix.get("kind") != "clear-facts" or not fix.get("ruling") or not fix.get("reason"):
        return []
    problems: list[str] = []
    was = fix.get("was") or {}
    for field in fix.get("clear") or []:
        if field not in CLEARABLE_NULL + CLEARABLE_GONE:
            problems.append(f"{company['id']}: {field} is not a field clear-facts empties")
        elif field not in was:
            problems.append(f"{company['id']}: clear {field} needs its value under `was`")
        elif company.get(field) == was[field]:
            if field in CLEARABLE_NULL:
                company[field] = None
            else:
                company.pop(field, None)
    # "owner decision 29" for an owner decision; a supervisor's sourced correction is named as itself.
    by = f"owner {fix['ruling']}" if str(fix["ruling"]).startswith("decision") else fix["ruling"]
    note = f"Facts taken out under {by} (registry-fixes, kind clear-facts, which gives the reason)."
    first_time = note not in (company.get("notes") or "")
    notes = company.get("notes") or ""
    for text in fix.get("notes_remove") or []:
        if text not in notes:
            if first_time:
                problems.append(f"{company['id']}: note text not found: {text[:60]}")
            continue
        while text in notes:
            at = notes.index(text)
            before, after = notes[:at].rstrip(), notes[at + len(text):].lstrip()
            # No space is left before closing punctuation: "('FOB at five quarries'; Sparta ...);" -> "(...');".
            notes = before + ("" if not before or after[:1] in ("", ")", "]", ",", ";", ".", ":") else " ") + after
    company["notes"] = f"{notes} {note}".strip() if first_time else (notes or None)
    return problems


def retier(company: dict, fix: dict) -> None:
    """A tier change the scout proposes under an owner decision. Allowed only
    when the fix names the decision (`ruling`), so the scout cannot re-tier a
    company on its own judgement."""
    climate = fix.get("climate") or {}
    # A reason correction that leaves the tier alone needs no ruling.
    if fix.get("kind") == "reason-only" and climate.get("reason"):
        company["climate"]["reason"] = climate["reason"]
        return
    if not (climate.get("tier") and fix.get("ruling")):
        return
    company["climate"].update(tier=climate["tier"], basis="agent")
    if climate.get("reason"):
        company["climate"]["reason"] = climate["reason"]
    if fix.get("sectors"):
        company["sectors"] = fix["sectors"]
    note = f"Tier set under owner {fix['ruling']}."
    if note not in (company.get("notes") or ""):
        company["notes"] = f"{company.get('notes') or ''} {note}".strip()


def apply_probe(company: dict, entry: dict) -> None:
    """A careers-page probe result: fill the careers address, and take a job
    board it found when the registry has none (ats type 'unknown')."""
    if entry.get("careers_url") and not company.get("careers_url"):
        company["careers_url"] = entry["careers_url"]
    boards = [b for b in (entry.get("ats") or []) if b.get("readable") and b.get("type") and b.get("board")
              and (b["type"], b["board"]) not in RETIRED_BOARDS]
    if entry.get("outcome") == "ats-found" and boards and company["ats"]["type"] == "unknown":
        company["ats"] = {"type": boards[0]["type"], "board": boards[0]["board"]}
        company["read"] = "auto"
        note = "Job board found by the collector's careers-page probe (data/screening/careers-probe-*.yml)."
        if note not in (company.get("notes") or ""):
            company["notes"] = f"{company.get('notes') or ''} {note}".strip()
    # A careers page the probe could read (or nearly) and no job board: the
    # careers-page reader (ats type 'other', the page as board) takes it.
    elif (entry.get("outcome") in CAREERS_READABLE and company["ats"]["type"] == "unknown"
          and company.get("careers_url")):
        company["ats"] = {"type": "other", "board": company["careers_url"]}
        company["read"] = "auto"


CAREERS_READABLE = {"ok", "partial", "none-open", "unclear"}

# Boards a registry fix found retired: a company's site can still link them, so a
# probe sees them again, but they no longer answer. One list, kept by the collector.
from pipeline.collect.probe_careers import RETIRED_BOARDS  # noqa: E402


def apply_ruling(company: dict, ruling: dict) -> None:
    if "tier" in ruling:
        company["climate"]["tier"] = ruling["tier"]
        company["climate"]["basis"] = ruling.get("basis", company["climate"].get("basis") or "agent")
    if "reason" in ruling:
        company["climate"]["reason"] = ruling["reason"]
    if "sectors" in ruling:
        company["sectors"] = ruling["sectors"]
    if "startup" in ruling:
        reason = ruling.get("startup_reason")
        if reason is None and ruling.get("startup_rule"):
            reason = rule_reason(company["startup"].get("reason"), ruling["startup_rule"])
        company["startup"] = {"status": ruling["startup"], "reason": reason or company["startup"].get("reason")}
    note = f"Owner ruling {ruling['q']} (2026-11-24) applied."
    if note not in (company.get("notes") or ""):
        company["notes"] = f"{company.get('notes') or ''} {note}".strip()


def rule_reason(old: str | None, rule: str) -> str:
    kept = re.sub(r"\s*(Older than 10 years: owner to decide\.|Needs a headcount figure before listing\.)", "", old or "").strip()
    if STARTUP_IN_BY_RULE[rule] in kept:       # already applied on an earlier run
        return kept
    return f"{kept} {STARTUP_IN_BY_RULE[rule]}".strip()


def summary(company: dict) -> str:
    return f"{company['climate']['tier']}/{company['startup']['status']}"


def merge_duplicates(companies: dict[str, dict], fixes: list[dict]) -> list[str]:
    """Drop a registry entry that a fix (kind: duplicate, with its source) says is another entry's company:
    `id` leaves, `duplicate_of` stays as it is. Returns the ids dropped."""
    dropped = []
    for fix in fixes:
        if fix.get("kind") != "duplicate" or not fix.get("source"):
            continue
        if fix.get("duplicate_of") == fix["id"] or fix.get("duplicate_of") not in companies:
            sys.exit(f"duplicate fix for {fix['id']}: {fix.get('duplicate_of')!r} is not another company in the registry")
        if companies.pop(fix["id"], None):
            dropped.append(fix["id"])
    return dropped


def main() -> int:
    registry = load_yaml(REGISTRY)
    original = copy.deepcopy(registry)
    review = {entry["id"]: entry for entry in load_yaml(REVIEW)["companies"]}
    # A file whose top level says `status: draft` is work in progress: skipped.
    proposal_files = [load_yaml(path) for path in sorted(SCREENING.glob(PROPOSAL_FILES))]
    skipped = sum(1 for data in proposal_files if data.get("status") == "draft")
    if skipped:
        print(f"skipped {skipped} proposals file(s) marked status: draft")
    proposals = [c for data in proposal_files if data.get("status") != "draft" for c in data["companies"]]
    fixes = [f for path in sorted(SCREENING.glob(FIX_FILES)) for f in load_yaml(path)["fixes"]]
    companies = {company["id"]: company for company in registry["companies"]}
    before = {cid: (summary(c), is_listed(c)) for cid, c in companies.items()}

    for cid, entry in review.items():
        if cid in companies:
            apply_review(companies[cid], entry)
    added = []
    for proposal in proposals:
        if proposal["id"] not in companies:
            companies[proposal["id"]] = proposal
            added.append(proposal["id"])
    merged = [cid for cid in merge_duplicates(companies, fixes) if cid in before]
    added = [cid for cid in added if cid in companies]
    if merged:
        print(f"duplicates dropped: {', '.join(merged)}")
    # Listing years the scout wrote only in prose: read them from its own
    # proposal text (the registry's reason is rewritten by startup_test).
    scout_reason = {p["id"]: (p.get("startup") or {}).get("reason") for p in proposals}
    for company in companies.values():
        if company.get("stage") == "public" and company.get("ipo_year") is None:
            year = listing_year(scout_reason.get(company["id"]) or company["startup"].get("reason"))
            if year:
                company["ipo_year"] = year

    for fix in fixes:
        if fix["id"] in companies:
            fill_missing(companies[fix["id"]], fix)
            retier(companies[fix["id"]], fix)
            replace_board(companies[fix["id"]], fix)
            new_website(companies[fix["id"]], fix)
            categorize(companies[fix["id"]], fix)
            set_offices(companies[fix["id"]], fix)
            set_divisions(companies[fix["id"]], fix)
            set_hq(companies[fix["id"]], fix)
            rename(companies[fix["id"]], fix)

    probes = [e for path in sorted(SCREENING.glob(PROBE_FILES)) for e in load_yaml(path).get("companies", [])]
    checked = board_fixed(fixes)
    for entry in probes:
        if entry.get("company_id") in companies and entry["company_id"] not in checked:
            apply_probe(companies[entry["company_id"]], entry)

    # Facts an owner decision rules out, after everything that could fill them again.
    cleared = [problem for fix in fixes if fix["id"] in companies for problem in clear_facts(companies[fix["id"]], fix)]
    if cleared:
        print("clear-facts left undone:\n  " + "\n  ".join(cleared))

    # Categories that give way to another the company holds (decision 35), after every
    # proposal and fix that sets categories.
    yielded = sum(drop_yielded_categories(company) for company in companies.values())
    if yielded:
        print(f"categories: {yielded} companies left Autonomy and robotics for Aerospace and space or Defense (decision 35)")

    # The agreed startup definition, for every company that has been looked at.
    # An owner ruling that names a company (OWNER_RULINGS) still wins, below.
    for company in companies.values():
        if company["startup"]["status"] != "unscreened":
            status, reason = startup_test(company)
            company["startup"] = {"status": status, "reason": reason}

    missing = [cid for cid in OWNER_RULINGS if cid not in companies]
    if missing:
        sys.exit(f"owner rulings name companies not in the registry: {missing}")
    for cid, ruling in OWNER_RULINGS.items():
        apply_ruling(companies[cid], ruling)

    # After every step that can set a tier (fixes, probes, owner rulings).
    cleared_sectors = sum(clear_out_tier_sectors(company) for company in companies.values())
    if cleared_sectors:
        print(f"sectors: cleared on {cleared_sectors} companies whose climate tier is out (decision 36)")

    ordered = [companies[cid] for cid in sorted(companies)]
    out = {"registry_version": registry["registry_version"], "companies": ordered}

    schema_reg, schemas = schema_registry()
    taxonomy = load_yaml(ROOT / "taxonomy.yml")
    problems = schema_errors(out, schemas["companies-file.schema.json"], schema_reg) or check_companies(out, taxonomy)
    if problems:
        print("\n".join(problems[:20]))
        sys.exit("the new registry does not validate; nothing written")
    if out == original:
        print("companies.yml already matches the screening and rulings; nothing written (change log kept).")
        return 0
    dump_yaml(out, REGISTRY, header=HEADER)

    lines = ["# Screening applied to companies.yml", "",
             f"Generated by `tools/apply_screening.py` on {TODAY}. Owner rulings are listed in that script with the question each settles.", ""]
    listed_now = [c for c in ordered if is_listed(c)]
    review_left = [c for c in ordered if c["climate"]["tier"] in ("core", "enabling") and c["startup"]["status"] != "in"]
    lines += [f"- Companies: {len(before)} before, {len(ordered)} after ({len(added)} added from proposals-01).",
              f"- Listed (core or enabling, startup in): {sum(v[1] for v in before.values())} before, {len(listed_now)} after.",
              f"- Tiers now: " + ", ".join(f"{k} {v}" for k, v in sorted(Counter(c['climate']['tier'] for c in ordered).items())) + ".", ""]
    lines += ["## Listing changes", "", "| Company | Before | After | Listed | Why |", "|---|---|---|---|---|"]
    for company in ordered:
        cid = company["id"]
        old = before.get(cid)
        now = (summary(company), is_listed(company))
        if old is None or old != now:
            why = f"owner ruling {OWNER_RULINGS[cid]['q']}" if cid in OWNER_RULINGS else ("new proposal" if old is None else "scout's check")
            lines.append(f"| {company['name']} | {old[0] if old else 'not in registry'} | {now[0]} | {'yes' if now[1] else 'no'} | {why} |")
    lines += ["", "## Core or enabling but not listed", "", "| Company | Startup status | Reason |", "|---|---|---|"]
    lines += [f"| {c['name']} | {c['startup']['status']} | {c['startup'].get('reason') or ''} |" for c in review_left]
    LOG.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")

    print(f"companies: {len(before)} -> {len(ordered)}; listed: {sum(v[1] for v in before.values())} -> {len(listed_now)}")
    print(f"core or enabling but not listed: {[c['id'] for c in review_left]}")
    print(f"wrote {REGISTRY.name} and {LOG.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
