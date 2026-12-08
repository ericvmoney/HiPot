"""Oracle Recruiting Cloud reader.

An Oracle Recruiting Cloud candidate site (Candidate Experience) loads its postings
from Oracle's public REST API on the company's own Oracle host, with no login:

    GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions
        ?onlyData=true&expand=requisitionList.secondaryLocations
        &finder=findReqs;siteNumber={site},limit=25,offset=N,sortBy=POSTING_DATES_DESC
    GET https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails
        ?expand=all&onlyData=true&finder=ById;Id="{id}",siteNumber={site}

The list answers one search item whose `requisitionList` holds up to 25 postings
and whose `TotalJobsCount` is the board's size. It has the title, posting date,
primary location and its country, secondary locations and workplace type, but
only a short summary of the description, so the reader asks each posting for its
details (one request per posting, kept for up to a week by reuse.DetailCache,
decision 33). Oracle publishes no rate limit: its hosts get 2 s between requests
(fetch.HOST_INTERVALS). Ford's host had no robots.txt (HTTP 404) on 2026-12-08.

The board token is "{pod}/{site}": the host's name before ".oraclecloud.com" and
the candidate site's number, for example "efds.fa.em5/CX_1" (Ford: host
efds.fa.em5.oraclecloud.com, site CX_1). A posting's address is its page on that
candidate site, https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{id}.
(A company can also map the site to its own domain, like Ford's apply.ford.com;
the Oracle address shows the same page and needs nothing beyond the token.)

Fields read. List: TotalJobsCount, requisitionList[] (Id, Title, PostedDate,
PrimaryLocation, PrimaryLocationCountry, secondaryLocations[].Name and
.CountryCode, WorkplaceTypeCode, WorkplaceType). Detail: ShortDescriptionStr,
ExternalDescriptionStr, ExternalResponsibilitiesStr, ExternalQualificationsStr
(HTML; the posting page shows them in that order), Category, JobSchedule,
RequisitionType, ContractType, WorkerType, ExternalPostedStartDate. There is no
structured pay: pay comes only from the posting's own text, read by the tagger.
The detail's workLocation is not used: Ford's Marshall postings give a Dearborn
"home based" address there.
"""
from __future__ import annotations

import re
from urllib.parse import urlencode

from pipeline.collect import normalize
from pipeline.collect.fetch import FetchError, Fetcher
from pipeline.collect.locations import fill_from_board, parse_location
from pipeline.collect.text import html_to_text

PAGE = 25
# A guard against a list that never ends, well above the largest board read (Ford: 871).
MAX_POSTINGS = 4000
_BOARD = re.compile(r"^([A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*)/([A-Za-z0-9_]+)$")
_WORKPLACE = {"ORA_ON_SITE": "onsite", "ORA_HYBRID": "hybrid", "ORA_REMOTE": "remote"}


def parse_board(board: str) -> tuple[str, str]:
    """(host, site) from a token like 'efds.fa.em5/CX_1'."""
    match = _BOARD.match(board or "")
    if not match or match.group(1).lower().endswith("oraclecloud.com"):
        raise FetchError(f"Oracle board must be '{{pod}}/{{site}}' (e.g. 'efds.fa.em5/CX_1'), not {board!r}")
    return f"{match.group(1).lower()}.oraclecloud.com", match.group(2)


def list_address(host: str, site: str, offset: int) -> str:
    query = {"onlyData": "true", "expand": "requisitionList.secondaryLocations",
             "finder": f"findReqs;siteNumber={site},limit={PAGE},offset={offset},sortBy=POSTING_DATES_DESC"}
    return f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?{urlencode(query)}"


def detail_address(host: str, site: str, posting_id: str) -> str:
    query = {"expand": "all", "onlyData": "true", "finder": f'ById;Id="{posting_id}",siteNumber={site}'}
    return f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitionDetails?{urlencode(query)}"


def posting_address(host: str, site: str, posting_id: str) -> str:
    return f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{posting_id}"


def _place(text: str | None, code: str | None) -> dict | None:
    """One location; the feed's country wins over a reading of the text."""
    text = (text or "").strip()
    code = code.strip().upper() if isinstance(code, str) and code.strip() else None
    if not text:
        return {"text": code, "country": code} if code else None
    found = parse_location(text)
    if code and found.get("country") != code:
        found = {"text": text, "country": code}
    return found


def _locations(item: dict) -> list[dict]:
    found = [_place(item.get("PrimaryLocation"), item.get("PrimaryLocationCountry"))]
    for other in item.get("secondaryLocations") or []:
        if isinstance(other, dict):
            found.append(_place(other.get("Name"), other.get("CountryCode")))
    found = [place for place in found if place]
    return list({place["text"].lower(): place for place in found}.values())


def _workplace(item: dict) -> str | None:
    kind = _WORKPLACE.get(item.get("WorkplaceTypeCode") or "")
    if kind:
        return kind
    text = (item.get("WorkplaceType") or "").lower()
    for word, value in (("hybrid", "hybrid"), ("remote", "remote"), ("on-site", "onsite"), ("onsite", "onsite")):
        if word in text:
            return value
    return None


def _description(info: dict, item: dict) -> str:
    parts: list[str] = []
    for key in ("ShortDescriptionStr", "ExternalDescriptionStr", "ExternalResponsibilitiesStr", "ExternalQualificationsStr"):
        source = info.get(key) if key in info else (item.get(key) if key == "ShortDescriptionStr" else None)
        text = html_to_text(source) if isinstance(source, str) else ""
        if not text or any(text[:80] in earlier for earlier in parts):
            continue                                       # already said by an earlier part
        parts = [earlier for earlier in parts if earlier not in text] + [text]   # a summary the full text repeats
    return "\n\n".join(parts)


def _draft(item: dict, info: dict, host: str, site: str) -> dict:
    posting_id = str(item.get("Id")).strip()
    title = (info.get("Title") or item.get("Title") or "").strip()
    terms = " ".join(str(info.get(key) or "") for key in ("JobSchedule", "RequisitionType", "ContractType", "WorkerType"))
    employment = normalize.employment_from_text(terms)
    title_kind = normalize.employment_from_title(title)
    if title_kind in ("intern", "contract"):
        employment = title_kind
    posted = normalize.iso_date(item.get("PostedDate")) or normalize.iso_date(info.get("ExternalPostedStartDate"))
    return normalize.draft(
        posting_id=posting_id,
        title=title,
        url=posting_address(host, site, posting_id),
        locations=_locations(item),
        workplace=_workplace(item) or _workplace(info),
        employment=employment if employment != "unknown" else title_kind,
        pay=None,
        posted_date=posted,
        department=normalize.department(info.get("Category")),
        description_text=_description(info, item),
    )


def read(board: str, fetcher: Fetcher) -> list[dict] | normalize.ReadResult:
    host, site = parse_board(board)
    details = normalize.Details(reuse=getattr(fetcher, "reuse", None))
    listed, total, offset = [], None, 0
    while offset < MAX_POSTINGS and not details.out_of_time():
        answer = fetcher.get_json(list_address(host, site, offset))
        search = (answer.get("items") or [{}])[0] if isinstance(answer, dict) else {}
        if not isinstance(search, dict):
            raise FetchError("Oracle list answer has no search item")
        page = [item for item in search.get("requisitionList") or [] if isinstance(item, dict) and item.get("Id")]
        if total is None:
            total = search.get("TotalJobsCount") or 0
        listed += page
        offset += PAGE
        if not page or offset >= total:
            break
    drafts, seen = [], set()
    for item in listed:
        posting_id = str(item["Id"]).strip()
        if posting_id in seen:
            continue
        seen.add(posting_id)
        # A failed request keeps the posting from the list without its description.
        address = detail_address(host, site, posting_id)
        answer = details.ask(lambda: ((fetcher.get_json(address) or {}).get("items") or [{}])[0] or {},
                             default={}, key=address)
        drafts.append(_draft(item, answer if isinstance(answer, dict) else {}, host, site))
    return details.result(fill_from_board(drafts))
