"""board.json packed (board_version 1, 2026-12-04, when the file reached 14.81 MB of the 15 MB file limit):
ids, addresses, pay-grade groups and place texts written once in a table, and the page's own unpack
(`<script id="board-pack">`) giving back exactly the board the publish step built. Synthetic postings."""
from __future__ import annotations

import json

from pipeline.io import ROOT, load_yaml
from pipeline.publish import build_board, dumps_board
from pipeline.publish.build import BOARD_VERSION, loads_board, pack_board, unpack_board
from pipeline.publish.pagejs import PageScripts
from tests.publish.test_publish import board_errors, company, job, jobs_file, registry

TAXONOMY = load_yaml(ROOT / "taxonomy.yml")


def graded_board() -> dict:
    jobs = []
    for n in range(12):
        jobs.append(job(f"gh{n}", "alpha", title=f"Battery Test Engineer {n}", url=f"https://job-boards.greenhouse.io/alpha/jobs/{4000 + n}",
                        locations=[{"text": "Denver, Colorado, United States"}, {"text": "Remote (United States)"}],
                        metros=["denver"], level="senior",
                        pay={"min": 100000 + 5000 * n, "max": 140000 + 5000 * n, "currency": "USD", "period": "year",
                             "basis": "feed"}))
    jobs.append(job("odd", "alpha", url="https://www.alpha.example/vacancy/estimator/"))
    jobs.append(job("bare", "alpha", url="https://alpha.example"))
    return build_board(jobs_file(jobs), registry([company("alpha", "core", "in")]), TAXONOMY)


def test_the_file_unpacks_to_the_board_that_was_built():
    board = graded_board()
    assert any("grade" in role for role in board["roles"])          # the grades are packed too
    assert board["board_version"] == BOARD_VERSION == 1 and not board_errors(board)
    text = dumps_board(board)
    assert loads_board(text) == board
    assert unpack_board(pack_board(board)) == board


def test_repeated_text_is_written_once():
    board = graded_board()
    packed = pack_board(board)
    assert "https://job-boards.greenhouse.io/alpha/jobs/" in packed["prefixes"]
    assert "https://www.alpha.example/vacancy/" in packed["prefixes"]       # a trailing slash is not the cut
    assert packed["places"] == ["Denver, Colorado, United States", "Remote (United States)"]
    graded = [role for role in packed["roles"] if "gr" in role]
    assert len(packed["grade_groups"]) < len(graded)
    for role in packed["roles"]:
        assert not {"id", "url", "grade", "loc"} & set(role)
    text = dumps_board(board)
    assert len(text) < len(json.dumps(board, ensure_ascii=False, separators=(",", ":")))


def test_the_page_unpacks_it_the_same_way():
    board = graded_board()
    with PageScripts("board-pack") as scripts:
        assert scripts.call("HiPotBoard.unpack", json.loads(dumps_board(board))) == board


def test_the_page_unpacks_after_checking_the_version():
    page = (ROOT / "site" / "index.html").read_text(encoding="utf-8")
    check = page.index("data.board_version !== BOARD_VERSION")
    assert check < page.index("data = HiPotBoard.unpack(data);") < page.index("prepare(data);", check)
