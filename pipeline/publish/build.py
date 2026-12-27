"""Build the board data file.

Rules, in the order they are applied:

1. The jobs file and the registry must pass the contract checks in
   `tools/validate.py`. Nothing is written from data that fails them.
2. A role reaches the file only when its company is listed (climate tier core
   or enabling, `tools.validate.is_listed`; decision 14) AND its
   function is listed (`listed: true` in taxonomy.yml,
   `tools.validate.listed_functions`). `include_unlisted=True` is a
   development switch that keeps every role and marks the file, each unlisted
   company and each unlisted function so the page can say so.
3. A role keeps only what a visitor needs. Null, empty and "unknown" values
   are left out to keep the file small; the page treats a missing field as
   "not stated". Pay is copied as published and never derived.
4. Location: the taxonomy block carries only the metros used by roles in the
   file, and a `states` list of the US states they name. Every role carries
   its states (`st`), so a role outside every metro can still be found.
5. The output depends only on the input: the generated time is the jobs
   file's own `generated_at`, roles are sorted newest first with a fixed
   tie-break, and keys are written in a fixed order. The same input gives the
   same bytes.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pipeline.publish import fresh
from pipeline.publish import grades as paygrades
from pipeline.publish.companies import build_companies
from pipeline.publish import pay as paybands
from pipeline.publish import wages as paywages
from pipeline.publish.states import US_STATES, elsewhere_states, metro_states, place_class, states_for
from tools.validate import (check_companies, check_jobs, company_categories, company_type, division_categories, is_listed,
                            listed_functions, registry_division_ids, schema_errors, schema_registry)

BOARD_VERSION = 1   # 1 (2026-12-04): the file is packed (pack_board); the page unpacks it to the shape in board.schema.json
COMPANY_TYPES = ("startup", "established", "unchecked")
COMPANY_TYPE_LABELS = {"startup": "Startup", "established": "Established", "unchecked": "Not yet checked"}
PAY_VERSION = 0

# Taxonomy lists the page needs labels for, in the order the page shows them.
TAXONOMY_KEYS = ("functions", "disciplines", "levels", "sectors", "stages", "workplace", "metros", "climate_tiers")


class PublishError(Exception):
    """The input failed a contract check; nothing should be written."""

    def __init__(self, problems: list[str]):
        super().__init__(f"{len(problems)} problem(s): " + "; ".join(problems[:5]))
        self.problems = problems


def _check_inputs(jobs_file: dict, registry_file: dict, taxonomy: dict) -> None:
    registry, schemas = schema_registry()
    problems = schema_errors(registry_file, schemas["companies-file.schema.json"], registry)
    if not problems:
        problems = check_companies(registry_file, taxonomy)
    if problems:
        raise PublishError([f"companies: {line}" for line in problems])
    problems = schema_errors(jobs_file, schemas["jobs-file.schema.json"], registry)
    if not problems:
        company_ids = {company["id"] for company in registry_file["companies"]}
        problems = check_jobs(jobs_file, taxonomy, company_ids, registry_division_ids(registry_file))
    if problems:
        raise PublishError([f"jobs: {line}" for line in problems])


def _labels(taxonomy: dict, kept: list[dict]) -> dict[str, list[dict[str, Any]]]:
    labels = {key: [{"id": entry["id"], "label": entry["label"]} for entry in taxonomy[key]] for key in TAXONOMY_KEYS}
    listed = listed_functions(taxonomy)
    for entry in labels["functions"]:
        if entry["id"] not in listed:
            entry["listed"] = False
    # The metro list has hundreds of regions; keep only those used, in taxonomy order.
    used_metros = {metro for job in kept for metro in job["metros"]}
    labels["metros"] = [entry for entry in labels["metros"] if entry["id"] in used_metros]
    used_states = {state for job in kept for state in states_for(job["locations"])}
    labels["states"] = [{"id": code.lower(), "label": name}
                        for code, name in sorted(US_STATES.items(), key=lambda item: item[1])
                        if code.lower() in used_states]
    return labels


def _company_record(company: dict) -> dict[str, Any]:
    record: dict[str, Any] = {"name": company["name"], "tier": company["climate"]["tier"], "type": company_type(company)}
    if company["climate"].get("reason"):
        record["reason"] = company["climate"]["reason"]
    if not company["climate"]["approved"]:
        record["provisional"] = True
    if company["sectors"]:
        record["sectors"] = list(company["sectors"])
    if company.get("stage"):
        record["stage"] = company["stage"]
    if company.get("hq"):
        record["hq"] = company["hq"]
    for key, source in (("website", "website"), ("careers", "careers_url")):
        if company.get(source):
            record[key] = company[source]
    categories = company_categories(company)
    if categories:
        record["cats"] = categories   # clean tech first when the tier makes it so (decision 23)
    if not is_listed(company):
        record["unlisted"] = True
    if company.get("divisions"):
        # Decision 38: a role in a division takes the division's sectors, categories and tier on the board.
        record["divs"] = {d["id"]: _division_record(d) for d in company["divisions"]}
    return record


def _division_record(division: dict) -> dict[str, Any]:
    record: dict[str, Any] = {"name": division["name"], "tier": division["tier"], "reason": division["reason"]}
    if division["sectors"]:
        record["sectors"] = list(division["sectors"])
    categories = division_categories(division)
    if categories:
        record["cats"] = categories
    if division.get("main"):
        record["main"] = True
    return record


def category_labels(taxonomy: dict) -> list[dict[str, Any]]:
    """The company categories for the board's filter, in taxonomy order. `default` marks the ones the board
    opens on (clean tech)."""
    return [{"id": entry["id"], "label": entry["label"], **({"default": True} if entry.get("default") else {})}
            for entry in taxonomy.get("categories", [])]


def default_categories(taxonomy: dict) -> set[str]:
    return {entry["id"] for entry in taxonomy.get("categories", []) if entry.get("default")}


def _role_date(job: dict) -> str:
    """The date a role is sorted by: the posted date, or the day it was first seen."""
    return job["posted_date"] or job["first_seen"][:10]


def _role_record(job: dict, metro_codes: dict[str, list[str]] | None = None) -> dict[str, Any]:
    record: dict[str, Any] = {
        "id": job["id"],
        "co": job["company_id"],
        "title": job["title"],
        "url": job["url"],
        "fn": job["function"],
    }
    if job.get("division"):
        record["dv"] = job["division"]   # its company's division (decision 38)
    if job["locations"]:
        record["loc"] = [place["text"] for place in job["locations"]]
    if job["metros"]:
        record["metros"] = list(job["metros"])
    states = states_for(job["locations"])
    if states:
        record["st"] = states
    # Outside every metro area (the owner's metro review): where, and which of its states it is "elsewhere in".
    where = place_class(job)
    if where:
        record["nm"] = where
    outside = elsewhere_states(job, metro_codes or {})
    if outside:
        record["es"] = outside
    if job.get("stale_since"):
        record["stale"] = job["stale_since"]   # decision 43: kept from the last good read while its vendor is down
    if job["workplace"] != "unknown":
        record["wp"] = job["workplace"]
    if job["disciplines"]:
        record["disc"] = list(job["disciplines"])
    if job["level"]:
        record["level"] = job["level"]
        if job["tagging"]["level_by"] == "years":
            # Inferred from the years asked, not stated in the title.
            record["lvb"] = "years"
    if job.get("experience_years") is not None:
        record["yrs"] = job["experience_years"]
    if job["employment"] not in ("unknown", "full-time"):
        record["emp"] = job["employment"]   # full-time is the usual case; the page tags only the others
    if job["pay"]:
        pay = job["pay"]
        record["pay"] = {"min": pay["min"], "max": pay["max"], "cur": pay["currency"], "per": pay["period"]}
    # The page dates a role by `posted`, else `seen`: the first-seen day is kept only when there is no posted date.
    if job["posted_date"]:
        record["posted"] = job["posted_date"]
    else:
        record["seen"] = job["first_seen"][:10]
    # The summary goes to summaries.json, not here: see build_outputs().
    return record


SUMMARY_CHARS = 300   # in summaries.json, which the page loads only when "From the posting" is first opened
SUMMARIES_VERSION = 0


def shorten(text: str, limit: int) -> str:
    """At most `limit` characters: whole sentences when one ends in the last 40%, else whole words and '…'."""
    text = text.strip()
    if len(text) <= limit:
        return text
    head = text[:limit]
    if head[-1] in ".!?" and text[limit] == " ":
        return head
    stop = max(head.rfind(". "), head.rfind("! "), head.rfind("? "))
    if stop >= limit * 0.6:
        return head[:stop + 1]
    space = head[:limit - 1].rfind(" ")
    cut = head[:space] if space > 0 else head[:limit - 1]
    return cut.rstrip(" ,;:-–—") + "…"


def is_abroad(job: dict) -> bool:
    """Decision 44: the role names at least one place and every place's country is known and not US.
    A role with any US place, a place of unknown country, or no place at all stays."""
    places = job.get("locations") or []
    return bool(places) and all(place.get("country") not in (None, "", "US") for place in places)


def _select(jobs_file: dict, registry_file: dict, taxonomy: dict, include_unlisted: bool) -> dict[str, Any]:
    """The roles that reach the board, newest first, with the counts the board reports."""
    _check_inputs(jobs_file, registry_file, taxonomy)

    companies = {company["id"]: company for company in registry_file["companies"]}
    functions = listed_functions(taxonomy)
    company_ok = {cid: is_listed(company) for cid, company in companies.items()}
    # Roles abroad leave first, even in a development build (decision 44); the other two counts are of what is left.
    left_out_abroad = sum(1 for job in jobs_file["jobs"] if is_abroad(job))
    open_jobs = [job for job in jobs_file["jobs"] if not is_abroad(job)]
    left_out_company = sum(1 for job in open_jobs if not company_ok[job["company_id"]])
    left_out_function = sum(1 for job in open_jobs
                            if company_ok[job["company_id"]] and job["function"] not in functions)
    kept = [job for job in open_jobs
            if include_unlisted or (company_ok[job["company_id"]] and job["function"] in functions)]

    # Newest first; ties broken by company name, title and id so the order never depends on the input order.
    kept.sort(key=lambda job: (companies[job["company_id"]]["name"].casefold(), job["title"].casefold(), job["id"]))
    kept.sort(key=_role_date, reverse=True)
    return {"companies": companies, "kept": kept,
            "left_out_company": left_out_company, "left_out_function": left_out_function,
            "left_out_abroad": left_out_abroad}


def build_board(jobs_file: dict, registry_file: dict, taxonomy: dict, include_unlisted: bool = False,
                grades: bool = True, seed_ids: set[str] = frozenset(), runs: dict | None = None) -> dict:
    """The board data alone; see build_outputs()."""
    return build_outputs(jobs_file, registry_file, taxonomy, include_unlisted, grades, seed_ids, runs)[0]


def build_outputs(jobs_file: dict, registry_file: dict, taxonomy: dict, include_unlisted: bool = False,
                  grades: bool = True, seed_ids: set[str] = frozenset(), runs: dict | None = None) -> tuple[dict, dict]:
    """(board, summaries); see build_all()."""
    built = build_all(jobs_file, registry_file, taxonomy, include_unlisted, grades, seed_ids, runs)
    return built["board"], built["summaries"]


def build_all(jobs_file: dict, registry_file: dict, taxonomy: dict, include_unlisted: bool = False,
              grades: bool = True, seed_ids: set[str] = frozenset(), runs: dict | None = None,
              careers_sites: dict | None = None) -> dict[str, dict]:
    """The board, the posting summaries and the Companies page's data (companies.py), from one selection of
    roles, so all three carry the same generated_at. Raises PublishError on input that fails the contracts.
    `careers_sites` is the collector's careers state (`sites`), which tells which careers pages are read weekly.

    The posting summaries are half of what a role would weigh, and the page shows them only behind
    "From the posting", so they are a separate file (summaries.json) that the page loads on demand.
    Each distinct text, cut to SUMMARY_CHARS, is stored once (many roles at a company share its blurb);
    a role carries its text's index as `sm`. Both files carry the same generated_at, so the page can
    tell a mismatched pair.

    `grades` adds a pay-vs-market grade to each role with a published range (see grades.py).
    `seed_ids` are the ids the collector primed from the old hub's seed; they are never new (see fresh.py).
    `runs` is the collector's run history (data/state/runs.json); without it, first reads are inferred.
    """
    selected = _select(jobs_file, registry_file, taxonomy, include_unlisted)
    companies, kept = selected["companies"], selected["kept"]
    left_out_company, left_out_function = selected["left_out_company"], selected["left_out_function"]
    left_out_abroad = selected["left_out_abroad"]

    used = {job["company_id"] for job in kept}
    company_records = {
        cid: _company_record(companies[cid])
        for cid in sorted(used, key=lambda cid: (companies[cid]["name"].casefold(), cid))
    }

    labels = _labels(taxonomy, kept)
    present = {record["type"] for record in company_records.values()}
    labels["company_types"] = [{"id": kind, "label": COMPANY_TYPE_LABELS[kind]} for kind in COMPANY_TYPES if kind in present]
    labels["categories"] = category_labels(taxonomy)
    metro_codes = {entry["id"]: metro_states(entry["label"]) for entry in taxonomy["metros"]}
    records = [_role_record(job, metro_codes) for job in kept]
    # New roles: first seen in the last 3 business days, not counting a company's first collection.
    read_ends = fresh.first_read_ends(jobs_file["jobs"], seed_ids, runs)
    new_ids = fresh.new_role_ids(kept, jobs_file["generated_at"], read_ends, seed_ids)
    for record in records:
        if record["id"] in new_ids:
            record["new"] = True
    labels["fresh"] = [{"id": "new", "label": "New in the last 3 business days"}]
    if grades:
        found = paygrades.grades(kept)
        for record in records:
            if record["id"] in found:
                record["grade"] = found[record["id"]]
        labels["grades"] = [{"id": key, "label": label} for key, label in paygrades.GRADES]
    texts: list[str] = []
    text_index: dict[str, int] = {}
    for job, record in zip(kept, records):
        if job.get("summary"):
            text = shorten(job["summary"], SUMMARY_CHARS)
            if text not in text_index:
                text_index[text] = len(texts)
                texts.append(text)
            record["sm"] = text_index[text]
    summaries = {"summaries_version": SUMMARIES_VERSION, "generated_at": jobs_file["generated_at"], "texts": texts}

    board = {
        "board_version": BOARD_VERSION,
        "generated_at": jobs_file["generated_at"],
        "source": jobs_file["source"],
        "scope": "all" if include_unlisted else "listed",
        "grades": grades,
        "counts": {
            "roles": len(kept),
            "companies": len(company_records),
            "roles_left_out": len(jobs_file["jobs"]) - len(kept),
            "left_out_abroad": left_out_abroad,
            "left_out_company": 0 if include_unlisted else left_out_company,
            "left_out_function": 0 if include_unlisted else left_out_function,
            "companies_provisional": sum(1 for record in company_records.values() if record.get("provisional")),
            "new": len(new_ids),
            "new_since": fresh.window_start(jobs_file["generated_at"]).isoformat(),
            "companies_by_type": {kind: sum(1 for record in company_records.values() if record["type"] == kind)
                                  for kind in COMPANY_TYPES},
            "roles_by_type": {kind: sum(1 for job in kept if company_type(companies[job["company_id"]]) == kind)
                              for kind in COMPANY_TYPES},
            "functions": {entry["id"]: sum(1 for job in kept if job["function"] == entry["id"])
                          for entry in taxonomy["functions"]},
            # A role counts once in each category its company is in.
            "categories": {entry["id"]: sum(1 for job in kept if entry["id"] in company_categories(companies[job["company_id"]]))
                           for entry in taxonomy.get("categories", [])},
        },
        "taxonomy": labels,
        "companies": company_records,
        "roles": records,
    }
    companies_file = build_companies(companies, kept, taxonomy, jobs_file["generated_at"], new_ids,
                                     include_unlisted=include_unlisted, careers_sites=careers_sites)
    return {"board": board, "summaries": summaries, "companies": companies_file}


def build_pay(jobs_file: dict, registry_file: dict, taxonomy: dict, include_unlisted: bool = False,
              wages: dict | None = None) -> dict:
    """Pay bands for the candidate pay page, from the roles the board opens on.

    The page has no category filter, so its bands follow the board's default view: roles at companies in
    a default category (clean tech, decision 23). Adjacent categories would otherwise move the clean-tech
    figures. A development build (`include_unlisted`) keeps every role.

    `wages` is the government wage reference (data/pay/bls-oews-2025.json); when given, the
    slice the page needs goes into `gov`.
    """
    selected = _select(jobs_file, registry_file, taxonomy, include_unlisted)
    kept, companies = selected["kept"], selected["companies"]
    shown = default_categories(taxonomy)
    if not include_unlisted and shown:
        kept = [job for job in kept if shown & set(company_categories(companies[job["company_id"]]))]
    found = paybands.bands(kept)
    out = {
        "pay_version": PAY_VERSION,
        "generated_at": jobs_file["generated_at"],
        "scope": "all" if include_unlisted else "listed",
        "categories": [] if include_unlisted else [entry["id"] for entry in taxonomy.get("categories", []) if entry.get("default")],
        "min_postings": paybands.MIN_BAND,
        "counts": {
            "postings": sum(1 for job in kept if paybands.usable_pay(job) and paybands.markets(job)),
            "year": sum(1 for job in kept if paybands.usable_pay(job) and job["pay"]["period"] == "year"
                        and paybands.markets(job)),
            "hour": sum(1 for job in kept if paybands.usable_pay(job) and job["pay"]["period"] == "hour"
                        and paybands.markets(job)),
            "left_out": sum(1 for job in kept if job["pay"] and not (paybands.usable_pay(job) and paybands.markets(job))),
        },
        "labels": {
            "groups": paybands.group_labels(taxonomy, (band["g"] for band in found)),
            "levels": [{"id": entry["id"], "label": entry["label"]} for entry in taxonomy["levels"]]
                      + [{"id": "none", "label": "Level not stated"}],
            "markets": paybands.market_labels(taxonomy, (band["m"] for band in found)),
        },
        "bands": found,
    }
    if wages:
        out["gov"] = paywages.page_wages(wages, found, (paybands.US, paybands.REMOTE))
    return out


def dumps_pay(pay: dict) -> str:
    """One band per line, like the board file."""
    head = {key: value for key, value in pay.items() if key != "bands"}
    lines = ["{"] + [f"{_compact(key)}:{_compact(value)}," for key, value in head.items()]
    lines.append('"bands":[')
    lines.append(",\n".join(_compact(band) for band in pay["bands"]))
    lines += ["]", "}"]
    return "\n".join(lines) + "\n"


def write_pay(pay: dict, path: Path | str) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dumps_pay(pay).encode("utf-8")
    path.write_bytes(data)
    return len(data)


def build_taxonomy_file(taxonomy: dict) -> dict:
    """The taxonomy the persona page needs: ids, labels and what each discipline covers."""
    def pick(key: str, *fields: str) -> list[dict]:
        return [{field: entry[field] for field in ("id", "label") + fields if field in entry} for entry in taxonomy[key]]
    return {
        "taxonomy_version": taxonomy.get("taxonomy_version"),
        "functions": pick("functions", "covers", "listed"),
        "disciplines": pick("disciplines", "covers"),
        "levels": pick("levels"),
        "sectors": pick("sectors"),
        "stages": pick("stages"),
        "metros": pick("metros"),
        # For grouping the persona page's metro picker by state, as the board's location list.
        "states": [{"id": code.lower(), "label": name} for code, name in sorted(US_STATES.items(), key=lambda item: item[1])],
    }


def write_taxonomy_file(taxonomy: dict, path: Path | str) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = (_compact(build_taxonomy_file(taxonomy)) + "\n").encode("utf-8")
    path.write_bytes(data)
    return len(data)


def _compact(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _split(text: str, separator: str) -> tuple[str, str]:
    """A role's id or address as (shared beginning, its own end): cut after the last separator, a
    trailing one not counted, so "https://x.com/jobs/123" and "https://x.com/vacancy/estimator/" share
    "https://x.com/jobs/" and "https://x.com/vacancy/" with their neighbours."""
    cut = text.rstrip(separator).rfind(separator) + 1
    return text[:cut], text[cut:]


def pack_board(board: dict) -> dict:
    """The board as the file carries it (board_version 1; board.json neared the 15 MB file limit on
    2026-12-04 at 14.81 MB). Three role fields repeat a lot, so they are written once in a table:
      - `id` becomes `i` and `url` becomes `u`, each [index into `prefixes`, the rest of the text];
      - `grade` becomes `gr`, [index into `grade_groups`, pct, v], with each group's [g, m, n, med] once;
      - `loc` becomes `l`, indexes into `places`, each place text once.
    Every other field is written as it is. unpack_board(), and HiPotBoard.unpack in the page's
    `<script id="board-pack">`, give back exactly the board this was made from."""
    prefixes: list[str] = []
    prefix_at: dict[str, int] = {}
    groups: list[list] = []
    group_at: dict[tuple, int] = {}
    places: list[str] = []
    place_at: dict[str, int] = {}

    def place(text: str) -> int:
        if text not in place_at:
            place_at[text] = len(places)
            places.append(text)
        return place_at[text]

    def prefix(text: str, separator: str) -> list:
        start, rest = _split(text, separator)
        if start not in prefix_at:
            prefix_at[start] = len(prefixes)
            prefixes.append(start)
        return [prefix_at[start], rest]

    roles = []
    for role in board["roles"]:
        packed: dict[str, Any] = {}
        for key, value in role.items():
            if key == "id":
                packed["i"] = prefix(value, ":")
            elif key == "url":
                packed["u"] = prefix(value, "/")
            elif key == "grade":
                group = (value["g"], value["m"], value["n"], value["med"])
                if group not in group_at:
                    group_at[group] = len(groups)
                    groups.append(list(group))
                packed["gr"] = [group_at[group], value["pct"], value["v"]]
            elif key == "loc":
                packed["l"] = [place(text) for text in value]
            else:
                packed[key] = value
        roles.append(packed)
    return {**{key: value for key, value in board.items() if key != "roles"},
            "prefixes": prefixes, "grade_groups": groups, "places": places, "roles": roles}


def unpack_board(data: dict) -> dict:
    """The board pack_board() was given, from the file's shape."""
    prefixes, groups, places = data["prefixes"], data["grade_groups"], data["places"]
    roles = []
    for packed in data["roles"]:
        role: dict[str, Any] = {}
        for key, value in packed.items():
            if key == "i":
                role["id"] = prefixes[value[0]] + value[1]
            elif key == "u":
                role["url"] = prefixes[value[0]] + value[1]
            elif key == "gr":
                g, m, n, med = groups[value[0]]
                role["grade"] = {"v": value[2], "g": g, "m": m, "n": n, "med": med, "pct": value[1]}
            elif key == "l":
                role["loc"] = [places[index] for index in value]
            else:
                role[key] = value
        roles.append(role)
    return {**{key: value for key, value in data.items() if key not in ("prefixes", "grade_groups", "places", "roles")},
            "roles": roles}


def loads_board(text: str) -> dict:
    """A board file's text, unpacked."""
    return unpack_board(json.loads(text))


def read_board(path: Path | str) -> dict:
    return loads_board(Path(path).read_text(encoding="utf-8"))


def dumps_board(board: dict) -> str:
    """Serialize, packed (pack_board), with one company and one role per line: small, stable, and readable in a diff."""
    packed = pack_board(board)
    lines = ["{"]
    for key in ("board_version", "generated_at", "source", "scope", "grades", "counts", "taxonomy"):
        lines.append(f"{_compact(key)}:{_compact(packed[key])},")
    lines.append('"companies":{')
    entries = [f"{_compact(cid)}:{_compact(record)}" for cid, record in packed["companies"].items()]
    lines.append(",\n".join(entries))
    lines.append("},")
    lines.append('"prefixes":[')
    lines.append(",\n".join(_compact(text) for text in packed["prefixes"]))
    lines.append("],")
    lines.append(f'"grade_groups":{_compact(packed["grade_groups"])},')
    lines.append(f'"places":{_compact(packed["places"])},')
    lines.append('"roles":[')
    lines.append(",\n".join(_compact(role) for role in packed["roles"]))
    lines.append("]")
    lines.append("}")
    return "\n".join(lines) + "\n"


def dumps_summaries(summaries: dict) -> str:
    """One text per line."""
    lines = ["{"] + [f"{_compact(key)}:{_compact(value)}," for key, value in summaries.items() if key != "texts"]
    lines.append('"texts":[')
    lines.append(",\n".join(_compact(text) for text in summaries["texts"]))
    lines += ["]", "}"]
    return "\n".join(lines) + "\n"


def write_summaries(summaries: dict, path: Path | str) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dumps_summaries(summaries).encode("utf-8")
    path.write_bytes(data)
    return len(data)


def dumps_companies(data: dict) -> str:
    """One company per line."""
    lines = ["{"] + [f"{_compact(key)}:{_compact(value)}," for key, value in data.items() if key != "companies"]
    lines.append('"companies":[')
    lines.append(",\n".join(_compact(record) for record in data["companies"]))
    lines += ["]", "}"]
    return "\n".join(lines) + "\n"


def write_companies(data: dict, path: Path | str) -> int:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    encoded = dumps_companies(data).encode("utf-8")
    path.write_bytes(encoded)
    return len(encoded)


def write_board(board: dict, path: Path | str) -> int:
    """Write the board file and return its size in bytes."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    data = dumps_board(board).encode("utf-8")
    path.write_bytes(data)
    return len(data)
