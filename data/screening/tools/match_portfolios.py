"""Match the national portfolio index (data/screening/portfolios/*.yml) against the registry.

Used by the A2 company scout for the national portfolio pass (PLAN.md decision 30). Reads nothing from the web.

A portfolio company matches a registry company by website domain, by normalized name, or by a name the scout
already tied to a registry id (the `registry_id` of an entry in data/screening/universe/*.yml, and the `was` name
of a `kind: name` registry fix). A company the regional passes already judged and left out (a universe entry whose
decision is not `registry`, or data/screening/rejected-01.yml) is reported as "judged before", with that decision.
Draft proposals (status: draft) count as "proposed".

    uv run python data/screening/tools/match_portfolios.py [--out unmatched.yml] [--funds lux,8vc]

Prints a coverage table per fund. --out writes every portfolio company not in the registry, with what is known.
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

import yaml

ROOT = Path(__file__).resolve().parents[3]
SCREENING = ROOT / "data" / "screening"
sys.path.insert(0, str(ROOT))
from tools.validate import is_listed  # noqa: E402

SUFFIX = re.compile(
    r"\b(inc|incorporated|llc|ltd|limited|corp|corporation|co|company|pbc|gmbh|sa|ag|plc|holdings|group|"
    r"technologies|technology|tech|labs|lab|systems|energy|industries|the)\b")
SHARED_HOSTS = {"linkedin.com", "twitter.com", "x.com", "crunchbase.com", "facebook.com", "medium.com",
                "github.com", "angel.co", "wellfound.com", "google.com", "youtube.com", "notion.site",
                "sites.google.com", "ycombinator.com"}


def norm_name(name: str | None) -> str:
    text = (name or "").lower().replace("&", " and ")
    text = re.sub(r"\(.*?\)", " ", text)
    text = re.sub(r"[^a-z0-9 ]+", " ", text)
    full = re.sub(r"\s+", "", text)
    bare = re.sub(r"\s+", "", SUFFIX.sub(" ", text))
    return bare or full


def domain(url: str | None) -> str | None:
    if not url:
        return None
    url = url.strip()
    if "://" not in url:
        url = "https://" + url
    host = (urlparse(url).hostname or "").lower()
    host = re.sub(r"^(www\d?|m)\.", "", host)
    if not host or host in SHARED_HOSTS or any(host.endswith("." + s) for s in SHARED_HOSTS):
        return None
    return host


def load(path: Path):
    with open(path, encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def build_index():
    registry = load(ROOT / "companies.yml")["companies"]
    by_id = {c["id"]: c for c in registry}
    names: dict[str, str] = {}
    domains: dict[str, str] = {}
    for c in registry:
        names.setdefault(norm_name(c["name"]), c["id"])
        names.setdefault(norm_name(c["id"].replace("-", " ")), c["id"])
        d = domain(c.get("website"))
        if d:
            domains.setdefault(d, c["id"])
    # Names the scout tied to registry ids, and names judged and left out.
    judged: dict[str, str] = {}
    judged_domains: dict[str, str] = {}
    for path in sorted((SCREENING / "universe").glob("*.yml")):
        for entry in load(path).get("companies") or []:
            rid, decision = entry.get("registry_id"), entry.get("decision")
            key, d = norm_name(entry.get("name")), domain(entry.get("website"))
            if rid in by_id:
                names.setdefault(key, rid)
                if d:
                    domains.setdefault(d, rid)
            elif decision and decision != "registry":
                why = f"{decision} ({path.stem}): {entry.get('reason') or ''}".strip()
                judged.setdefault(key, why[:200])
                if d:
                    judged_domains.setdefault(d, why[:200])
    for path in sorted(SCREENING.glob("registry-fixes-*.yml")):
        for fix in load(path).get("fixes") or []:
            if fix.get("kind") == "name" and fix.get("was") and fix["id"] in by_id:
                names.setdefault(norm_name(fix["was"]), fix["id"])
    for entry in load(SCREENING / "rejected-01.yml").get("companies") or []:
        judged.setdefault(norm_name(entry["name"]), f"rejected-01: {entry.get('reason') or ''}"[:200])
    proposed: dict[str, str] = {}
    for path in sorted(SCREENING.glob("proposals-*.yml")):
        data = load(path)
        if data.get("status") != "draft":
            continue
        for p in data.get("companies") or []:
            proposed[norm_name(p.get("name"))] = f"{path.name}: {p['id']}"
            d = domain(p.get("website"))
            if d:
                proposed[d] = f"{path.name}: {p['id']}"
    return by_id, names, domains, judged, judged_domains, proposed


def match(entry, index):
    by_id, names, domains, judged, judged_domains, proposed = index
    d, key = domain(entry.get("website")), norm_name(entry.get("name"))
    if d and d in domains:
        return "registry", by_id[domains[d]], "domain"
    if key and key in names:
        return "registry", by_id[names[key]], "name"
    if (d and d in proposed) or key in proposed:
        return "proposed", proposed.get(d) or proposed.get(key), None
    if (d and d in judged_domains) or key in judged:
        return "judged", judged_domains.get(d) or judged.get(key), None
    return "new", None, None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out")
    ap.add_argument("--funds")
    args = ap.parse_args()
    index = build_index()
    wanted = set(args.funds.split(",")) if args.funds else None
    rows, unmatched = [], {}
    print(f"{'fund':28} {'size':>5} {'in reg':>6} {'listed':>6} {'read':>5} {'prop':>5} {'judged':>6} {'new':>5}")
    for path in sorted((SCREENING / "portfolios").glob("*.yml")):
        data = load(path)
        if not isinstance(data, dict) or "fund" not in data:
            continue   # a triage or identity result kept beside the fund files
        if wanted and data["fund"] not in wanted:
            continue
        counts = dict(reg=0, listed=0, read=0, proposed=0, judged=0, new=0)
        for entry in data.get("companies") or []:
            kind, found, how = match(entry, index)
            if kind == "registry":
                counts["reg"] += 1
                counts["listed"] += is_listed(found)
                counts["read"] += bool(is_listed(found) and found.get("read") == "auto")
            else:
                counts[kind] += 1
                key = domain(entry.get("website")) or norm_name(entry.get("name"))
                item = unmatched.setdefault(key, {"name": entry.get("name"), "website": entry.get("website"),
                                                  "funds": [], "labels": [], "status": kind, "known": found})
                item["funds"].append(data["fund"])
                if entry.get("page_label"):
                    item["labels"].append(str(entry["page_label"]))
                if entry.get("hq") and not item.get("hq"):
                    item["hq"] = entry["hq"]
        size = len(data.get("companies") or [])
        rows.append((data["fund"], size, counts))
        print(f"{data['fund']:28} {size:>5} {counts['reg']:>6} {counts['listed']:>6} {counts['read']:>5} "
              f"{counts['proposed']:>5} {counts['judged']:>6} {counts['new']:>5}")
    if args.out:
        # A hint for the identity pass, not a match: a registry name that starts with the portfolio name or the
        # other way round ("Heart" and "Heart Aerospace"), for names of 5 characters or more.
        by_id, names = index[0], index[1]
        for item in unmatched.values():
            key = norm_name(item["name"])
            if len(key) >= 5:
                hits = sorted({rid for n, rid in names.items() if len(n) >= 5 and (n.startswith(key) or key.startswith(n))})
                if hits:
                    item["maybe"] = hits[:5]
        with open(args.out, "w", encoding="utf-8") as fh:
            yaml.safe_dump(sorted(unmatched.values(), key=lambda x: (x["status"], x["name"] or "")), fh,
                           sort_keys=False, allow_unicode=True, width=120)
        print(f"wrote {len(unmatched)} unmatched companies to {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
