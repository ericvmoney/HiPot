"""Oracle Recruiting Cloud reader: Ford's candidate site CX_1 on efds.fa.em5.oraclecloud.com.

Fixtures are trimmed from the answers of 2026-12-08 (descriptions shortened; one
posting, 90001, is synthetic and has no detail, to exercise the fallback).
Nothing here touches the network.
"""
from __future__ import annotations

import copy
from datetime import datetime, timezone
from urllib.parse import parse_qs, urlsplit

import pytest
from collect_helpers import FIXTURES, company

from pipeline.collect import oracle, run
from pipeline.collect.fetch import FetchError
from pipeline.collect.reuse import DetailCache
from pipeline.collect.state import SeenState
from pipeline.io import load_json
from tools.validate import schema_errors, schema_registry

REGISTRY, SCHEMAS = schema_registry()
BOARD = "efds.fa.em5/CX_1"
HOST = "efds.fa.em5.oraclecloud.com"


class OracleSite:
    """Answers the list (sliced by the finder's offset and limit) and the details, and records each address."""

    def __init__(self) -> None:
        self.listing = load_json(FIXTURES / "oracle_ford_list.json")
        self.details = load_json(FIXTURES / "oracle_ford_details.json")
        self.calls: list[str] = []

    def get_json(self, url: str, params=None):
        assert params is None, "the reader builds its addresses itself, so --record and --replay see them whole"
        self.calls.append(url)
        parts = urlsplit(url)
        assert parts.netloc == HOST
        finder = parse_qs(parts.query)["finder"][0]
        fields = dict(piece.split("=", 1) for piece in finder.split(";", 1)[1].split(","))
        if parts.path.endswith("/recruitingCEJobRequisitions"):
            assert fields["siteNumber"] == "CX_1"
            answer = copy.deepcopy(self.listing)
            offset, limit = int(fields["offset"]), int(fields["limit"])
            search = answer["items"][0]
            search["requisitionList"] = search["requisitionList"][offset:offset + limit]
            return answer
        assert parts.path.endswith("/recruitingCEJobRequisitionDetails")
        posting_id = fields["Id"].strip('"')
        if posting_id not in self.details:
            raise FetchError("HTTP 404: no board at this address (wrong or retired board token)")
        return copy.deepcopy(self.details[posting_id])


def by_id(drafts):
    return {draft["posting_id"]: draft for draft in drafts}


def test_the_board_token_names_the_host_and_the_site():
    assert oracle.parse_board("efds.fa.em5/CX_1") == ("efds.fa.em5.oraclecloud.com", "CX_1")
    assert oracle.posting_address(HOST, "CX_1", "55220") == (
        "https://efds.fa.em5.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/55220")
    for bad in ("efds.fa.em5.oraclecloud.com/CX_1", "CX_1", "efds.fa.em5", "", None):
        with pytest.raises(FetchError):
            oracle.parse_board(bad)
    assert run.board_problem(company("ford", "oracle", BOARD)) is None
    assert "'{pod}/{site}'" in run.board_problem(company("ford", "oracle", "https://apply.ford.com/en/sites/CX_1"))


def test_ford_postings_are_read_from_the_list_and_details():
    site = OracleSite()
    drafts = by_id(oracle.read(BOARD, site))
    assert list(drafts) == ["55220", "73792", "90001"]

    marshall = drafts["55220"]
    assert marshall["title"] == "Production Operator, 2nd Shift, BlueOval Battery Park Michigan"
    assert marshall["url"] == "https://efds.fa.em5.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/55220"
    # The primary location, not the detail's "home based" Dearborn work address.
    assert marshall["locations"] == [{"text": "Marshall, MI, United States", "city": "Marshall", "state": "MI", "country": "US"}]
    assert marshall["workplace"] == "onsite" and marshall["employment"] == "full-time"
    assert marshall["posted_date"] == "2026-12-08" and marshall["department"] == "Manufacturing"
    assert marshall["pay"] is None                                     # no structured pay: only the text, for the tagger
    text = marshall["description_text"]
    assert text.startswith("At BlueOval Battery Park Michigan, we are not just")
    for part in ("you will...", "Key responsibilities include", "Safely operate automated machinery", "Minimum requirements"):
        assert part in text

    hanoi = drafts["73792"]
    assert hanoi["locations"] == [{"text": "Ha Noi (Province), Viet Nam", "country": "VN"}]   # the feed's country
    assert hanoi["workplace"] == "hybrid" and hanoi["department"] == "Sales"
    # The summary the full description repeats is said once.
    assert hanoi["description_text"].count("Lead wholesale planning") == 1
    assert "Five years in automotive sales" in hanoi["description_text"]

    energy = drafts["90001"]                                           # no detail: kept from the list
    assert energy["title"].endswith(", Ford Energy")
    assert [place["text"] for place in energy["locations"]] == ["Glendale, KY, United States", "Dearborn, MI, United States"]
    assert energy["description_text"] == "Ford Energy builds stationary battery storage. #FordEnergy"
    assert energy["workplace"] is None and energy["department"] is None


def test_the_list_is_paged_until_the_total(monkeypatch):
    monkeypatch.setattr(oracle, "PAGE", 2)
    site = OracleSite()
    assert len(oracle.read(BOARD, site)) == 3
    lists = [call for call in site.calls if "recruitingCEJobRequisitions?" in call]
    assert len(lists) == 2 and "offset%3D2" in lists[1]                 # 3 postings, 2 a page, then stop


def test_a_second_read_asks_only_for_the_list():
    site = OracleSite()
    site.reuse = DetailCache(now=datetime(2026, 12, 8, tzinfo=timezone.utc))
    first = oracle.read(BOARD, site)
    asked = len(site.calls)
    second = oracle.read(BOARD, site)
    assert second == first
    # The missing detail (90001) is asked again; the two kept answers are not.
    assert [call for call in site.calls[asked:] if "Details" in call] == [oracle.detail_address(HOST, "CX_1", "90001")]


def test_ford_through_the_run_fits_the_contract():
    ford = {**company("ford-motor-company", "oracle", BOARD, tier="out"), "categories": ["automotive"]}
    raw = run.collect([ford], OracleSite(), SeenState(), readers={"oracle": oracle.read},
                      now=lambda: "2026-12-08T12:00:00Z")
    assert raw["run"]["companies"][0]["status"] == "ok" and raw["run"]["companies"][0]["postings"] == 3
    assert schema_errors(raw, SCHEMAS["raw-jobs-file.schema.json"], REGISTRY) == []
    jobs = {job["source"]["posting_id"]: job for job in raw["jobs"]}
    assert jobs["55220"]["source"] == {"ats": "oracle", "board": BOARD, "posting_id": "55220", "read": "auto"}
    assert jobs["55220"]["metros"] and jobs["73792"]["metros"] == []
    assert run.READERS["oracle"] is oracle.read
