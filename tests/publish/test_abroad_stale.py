"""Decision 44 (roles abroad leave the board) and decision 43 (stale roles are labelled, never new)."""
from __future__ import annotations

import pytest

from pipeline.publish import build_board, build_pay
from pipeline.publish.build import build_all, is_abroad
from pipeline.publish.fresh import new_role_ids
from tests.publish.test_publish import TAXONOMY, board_errors, company, job, jobs_file, registry
from tests.publish.test_page import PAGE

PAY = {"min": 150000, "max": 190000, "currency": "USD", "period": "year", "basis": "feed"}


def place(text, country=None):
    return {"text": text, **({"country": country} if country else {})}


@pytest.mark.parametrize("places, abroad", [
    ([place("Toronto, ON", "CA")], True),
    ([place("Toronto, ON", "CA"), place("Remote", "GB")], True),
    ([place("Toronto, ON", "CA"), place("Denver, CO", "US")], False),     # any US place keeps it
    ([place("Toronto, ON", "CA"), place("Somewhere")], False),            # an unknown country keeps it
    ([place("Remote")], False),
    ([place("Denver, CO", "US")], False),
    ([], False),                                                          # no place named: kept
])
def test_a_role_is_abroad_only_when_every_place_is_known_and_not_us(places, abroad):
    assert is_abroad(job("x1", "alpha", locations=places)) is abroad


def setup():
    reg = registry([company("alpha", "core", "in")])
    jobs = [job("home", "alpha", locations=[place("Denver, CO", "US")], pay=PAY, function="engineering"),
            job("away", "alpha", locations=[place("Toronto, remote", "CA")], pay=PAY, function="engineering"),
            job("both", "alpha", locations=[place("Toronto", "CA"), place("Austin, TX", "US")]),
            job("blank", "alpha")]
    return jobs_file(jobs), reg


def test_abroad_roles_leave_the_board_and_are_counted_on_their_own():
    jobs, reg = setup()
    board = build_board(jobs, reg, TAXONOMY)
    assert sorted(role["id"] for role in board["roles"]) == ["blank", "both", "home"]
    counts = board["counts"]
    assert counts["left_out_abroad"] == 1 and counts["roles_left_out"] == 1
    assert counts["left_out_company"] == 0 and counts["left_out_function"] == 0
    assert counts["functions"]["engineering"] == 3
    assert board_errors(board) == []
    # A development build drops them too: the rule is not a listing choice.
    dev = build_board(jobs, reg, TAXONOMY, include_unlisted=True)
    assert "away" not in {role["id"] for role in dev["roles"]} and dev["counts"]["left_out_abroad"] == 1


def test_the_company_and_function_counts_are_of_the_roles_that_remain_after_abroad():
    reg = registry([company("alpha", "core", "in"), company("beta", "out", "in")])
    jobs = jobs_file([job("a1", "alpha"), job("b1", "beta"), job("b2", "beta", locations=[place("Berlin", "DE")])])
    counts = build_board(jobs, reg, TAXONOMY)["counts"]
    assert (counts["left_out_abroad"], counts["left_out_company"], counts["roles_left_out"]) == (1, 1, 2)


def test_abroad_roles_are_in_no_pay_band_and_no_company_open_role_count():
    jobs, reg = setup()
    built = build_all(jobs, reg, TAXONOMY)
    alpha = next(c for c in built["companies"]["companies"] if c["id"] == "alpha")
    assert alpha["roles"] == 3
    assert build_pay(jobs, reg, TAXONOMY)["counts"]["left_out"] == 0   # 'away' has pay but is not in any count
    only_away = jobs_file([job("away", "alpha", locations=[place("Toronto", "CA")], pay=PAY)])
    assert build_pay(only_away, reg, TAXONOMY)["counts"]["postings"] == 0
    assert next(c for c in build_all(only_away, reg, TAXONOMY)["companies"]["companies"] if c["id"] == "alpha")["roles"] == 0


def test_a_stale_role_carries_its_date_and_is_never_new():
    reg = registry([company("alpha", "core", "in")])
    fresh_job = job("f1", "alpha", first_seen="2026-11-23T08:00:00-07:00")
    stale = dict(job("s1", "alpha", first_seen="2026-11-23T08:00:00-07:00"), stale_since="2026-11-22")
    read_ends = {"alpha": __import__("datetime").datetime.fromisoformat("2026-11-01T00:00:00-07:00")}
    found = new_role_ids([fresh_job, stale], "2026-11-23T12:00:00-07:00", read_ends)
    assert found == {"f1"}
    # The board's role carries it as a short optional field.
    from pipeline.publish.build import _role_record
    assert _role_record(stale, {})["stale"] == "2026-11-22" and "stale" not in _role_record(fresh_job, {})
    assert reg


def test_the_page_says_in_plain_words_that_a_stale_role_may_be_gone():
    assert "role.stale" in PAGE and "may be gone" in PAGE
    assert "job system has not answered since" in PAGE
