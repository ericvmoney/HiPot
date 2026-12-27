"""Ranking roles for a persona (Milestone 2): the board's own code (`<script id="hipot-rank">` in
site/index.html), run in V8. It ranks roles for a person, never people."""
from __future__ import annotations

import re

import pytest

from pipeline.publish.pagejs import PageScripts, script_block
from tests.publish.test_page import PAGE, SCRIPT

LABELS = {
    "functions": {"engineering": "Engineering", "technician": "Technicians", "supply-chain": "Supply chain"},
    "disciplines": {"controls": "Controls", "systems": "Systems", "mechanical": "Mechanical", "firmware": "Firmware and embedded", "software": "Software", "data": "Data", "electrical": "Electrical"},
    "levels": {"mid": "Mid", "senior": "Senior", "staff": "Staff", "principal": "Principal", "manager": "Manager", "director": "Director"},
    "metros": {"denver": "Denver-Aurora-Greeley, CO", "austin-tx": "Austin-Round Rock-San Marcos, TX"},
    "sectors": {"energy-storage": "Energy storage", "solar": "Solar", "fission": "Nuclear fission"},
    "stages": {"series-a": "Series A", "series-b": "Series B", "late": "Series D and later"},
}

PERSONA = {
    "persona_version": 0,
    "generated": {"by": "form", "on_device": True, "date": "2026-11-25"},
    "disciplines": ["controls", "systems"], "level": "staff",
    "skills": [{"name": "Simulink", "years": 9, "evidence": "Built the Simulink plant model"}],
    "locations": {"metros": ["denver"], "remote": True, "relocate": False},
    "preferences": {"sectors": ["energy-storage"], "stage": ["series-a", "series-b"], "min_base_usd": 185000},
    "exclude": {"sectors": ["fission"], "companies": ["Acme Reactors"]},
    "notes": "private note",
}

COMPANY = {"id": "kestrel", "name": "Kestrel", "sectors": ["energy-storage"], "stage": "series-a"}


def role(**fields):
    base = {"fn": "engineering", "level": "staff", "disc": ["controls"], "metros": ["denver"], "loc": ["Denver, CO"], "wp": "hybrid",
            "pay": {"min": 185000, "max": 220000, "cur": "USD", "per": "year"}}
    base.update(fields)
    return base


@pytest.fixture(scope="module")
def js():
    with PageScripts("hipot-rank") as scripts:
        yield scripts


def match(js, the_role, persona=PERSONA, company=COMPANY):
    return js.eval(f"HiPotRank.match({_j(the_role)}, {_j(company)}, HiPotRank.normalize({_j(persona)}), {_j(LABELS)})")


def _j(value):
    import json
    return json.dumps(value)


def test_a_perfect_fit_scores_100_and_says_why_in_one_line(js):
    result = match(js, role(wp="remote"))
    assert result["score"] == 100 and result["excluded"] is None
    assert result["why"] == "Controls · Staff · Denver or remote · energy storage · Series A · pays $185K–$220K"


def test_normalize_rejects_what_is_not_a_persona_and_defaults_to_engineering(js):
    for bad in ({}, {"persona_version": 1, "disciplines": ["controls"]}, {"persona_version": 0, "disciplines": []}, [1, 2],
                {"persona_version": 0, "functions": ["engineering", "supply-chain"], "disciplines": []}):
        with pytest.raises(Exception):
            js.call("HiPotRank.normalize", bad)
    assert js.call("HiPotRank.normalize", {"persona_version": 0, "disciplines": ["controls"]})["functions"] == ["engineering"]


def test_the_function_counts(js):
    assert match(js, role())["parts"]["fn"] == 15
    tech = match(js, role(fn="technician"))
    assert tech["parts"]["fn"] == 0 and tech["why"].startswith("Technicians role")


def test_the_personas_discipline_order_is_its_weight(js):
    first, second = match(js, role(disc=["controls"])), match(js, role(disc=["systems"]))
    both, other, unknown = match(js, role(disc=["controls", "systems"])), match(js, role(disc=["mechanical"])), match(js, role(disc=[]))
    assert both["parts"]["disc"] == first["parts"]["disc"] == 25
    assert 25 > second["parts"]["disc"] > unknown["parts"]["disc"] > other["parts"]["disc"] == 0
    # A second shared discipline adds a little to a lower one.
    three = dict(PERSONA, disciplines=["mechanical", "controls", "systems"])
    assert match(js, role(disc=["controls", "systems"]), three)["parts"]["disc"] > match(js, role(disc=["controls"]), three)["parts"]["disc"]
    assert other["why"].startswith("Mechanical, not one of your disciplines")


@pytest.mark.parametrize("level,points,said", [
    # One step off earns 12, two steps 4 (decision 42; 9 and 3 until then).
    ("staff", 15, "Staff"), ("senior", 12, "Senior (one level down)"), ("principal", 12, "Principal (one level up)"),
    ("manager", 12, "Manager (a management role)"), ("mid", 4, "Mid (2 levels down)"), ("director", 4, "Director (one level up)"),
    (None, 6, "level not stated"),
])
def test_level_fit_exact_then_one_step_then_further(js, level, points, said):
    result = match(js, role(level=level))
    assert result["parts"]["level"] == points and said in result["why"]


def test_place_metro_remote_and_relocation(js):
    assert match(js, role())["parts"]["place"] == 20
    assert match(js, role(metros=[], loc=["Remote, US"], wp="remote"))["parts"]["place"] == 20
    elsewhere = role(metros=["austin-tx"], loc=["Round Rock, TX"], wp="onsite")
    not_moving = match(js, elsewhere)
    assert not_moving["parts"]["place"] == -10 and "Round Rock, not where you want to work" in not_moving["why"]
    moving = dict(PERSONA, locations={"metros": ["denver"], "remote": False, "relocate": True})
    assert match(js, elsewhere, moving)["parts"]["place"] == 10
    unstated = dict(PERSONA, locations={"metros": ["denver"], "remote": False})
    assert match(js, elsewhere, unstated)["parts"]["place"] == 5
    not_remote = dict(PERSONA, locations={"metros": ["denver"], "remote": False})
    assert match(js, role(metros=[], loc=["Remote"], wp="remote"), not_remote)["parts"]["place"] == 8


OUTSIDE = "outside the places you listed"


def test_a_place_the_persona_does_not_list_is_left_out(js):
    # The owner, 2026-12-08: "if a metro isn't included at all in a persona it should be explicitly EXCLUDED" (decision 42).
    elsewhere = role(metros=["austin-tx"], loc=["Round Rock, TX"], wp="onsite")
    remote_role = role(metros=[], loc=["Remote, US"], wp="remote")
    assert match(js, role())["excluded"] is None and match(js, remote_role)["excluded"] is None
    assert match(js, elsewhere)["excluded"] == OUTSIDE
    # Even for a persona that would move, and for a remote role when remote is not listed.
    moving = dict(PERSONA, locations={"metros": ["denver"], "remote": False, "relocate": True})
    assert match(js, elsewhere, moving)["excluded"] == OUTSIDE and match(js, remote_role, moving)["excluded"] == OUTSIDE
    # A hybrid or remote role in a listed metro area stays; a role outside every metro area, or abroad, does not.
    assert match(js, role(wp="hybrid"))["excluded"] is None and match(js, role(wp="remote"), moving)["excluded"] is None
    assert match(js, role(metros=[], st=["co"], loc=["Craig, CO"], wp="onsite"))["excluded"] == OUTSIDE
    assert match(js, role(metros=[], loc=["Germany - Remote"], wp="remote"))["excluded"] == OUTSIDE
    # Remote only: only remote US roles.
    remote_only = dict(PERSONA, locations={"metros": [], "remote": True})
    assert match(js, remote_role, remote_only)["excluded"] is None and match(js, role(), remote_only)["excluded"] == OUTSIDE
    # A persona that lists no place and does not ask for remote is not limited.
    anywhere = dict(PERSONA, locations={"metros": [], "remote": False})
    assert match(js, elsewhere, anywhere)["excluded"] is None and match(js, remote_role, anywhere)["excluded"] is None


@pytest.mark.parametrize("places,abroad", [
    (["United Kingdom - Remote"], True), (["United-Kingdom---Remote"], True), (["Germany - Remote"], True),
    (["Remote Latin America based"], True), (["Remote - Toronto, Ontario, Canada"], True), (["Remote, EMEA", "United Kingdom"], True),
    (["Canada - Remote", "US - Remote"], False), (["Remote"], False), (["Remote, USA"], False), (["US-CA-Remote"], False),
    (["Remote in the U.S"], False), (["Remote (United States)"], False), ([], False),
    (["Sydney", "Remote"], True), (["London; Remote"], True),   # a bare "Remote" beside a named place says nothing (2026-12-08)
])
def test_remote_means_remote_in_the_us(js, places, abroad):
    result = match(js, role(metros=[], loc=places, wp="remote"))
    if abroad:
        assert result["parts"]["place"] == -10   # this persona will not relocate
        assert result["why"].split(" · ")[2].startswith("remote from ") and result["why"].split(" · ")[2].endswith(", outside the US")
    else:
        assert result["parts"]["place"] == 20 and " · remote · " in result["why"]


@pytest.mark.parametrize("title,abroad", [
    ("Lead FPGA Development Engineer Leader (m,f,d)", True), ("Controls Engineer (m/w/d)", True),
    ("Commissioning Engineer (all genders)", True), ("Controls Engineer", False), ("Engineer (Remote)", False),
])
def test_a_remote_posting_written_for_europe_is_abroad(js, title, abroad):
    # German-speaking boards add "(m/f/d)" to titles; such a role saying only "Remote" is not a US remote role.
    found = js.call("HiPotRank.abroad", role(metros=[], loc=["Remote"], wp="remote", title=title))
    assert (found == "Europe") is abroad


def test_a_role_abroad_gains_nothing_for_place_even_when_the_candidate_would_move(js):
    moving = dict(PERSONA, locations={"metros": ["denver"], "remote": True, "relocate": True})
    uk = match(js, role(metros=[], loc=["United Kingdom - Remote"], wp="remote"), moving)
    assert uk["parts"]["place"] == 0 and "remote from United Kingdom, outside the US" in uk["why"]
    onsite = match(js, role(metros=[], loc=["Bengaluru, India"], wp="onsite"), moving)
    assert onsite["parts"]["place"] == 0 and "Bengaluru, India, outside the US" in onsite["why"]
    # A US state or metro area on the role settles it, whatever else the text says.
    assert match(js, role(metros=[], st=["ca"], loc=["United Kingdom; San Jose"], wp="remote"), moving)["parts"]["place"] == 20


def test_non_technical_work_needs_no_discipline(js):
    supply = dict(PERSONA, functions=["supply-chain"], disciplines=[], level="manager")
    for disc in ([], ["manufacturing"]):
        result = match(js, role(fn="supply-chain", level="manager", disc=disc), supply)
        assert result["parts"]["disc"] == 12.5 and result["why"].startswith("Supply chain · Manager")
    assert js.call("HiPotRank.describe", js.call("HiPotRank.normalize", supply), LABELS).startswith("Supply chain · Manager")
    # Engineering, science and technician work still need one, as tools/validate.check_persona says.
    for functions in ([], ["engineering"], ["supply-chain", "technician"]):
        with pytest.raises(Exception):
            js.call("HiPotRank.normalize", dict(PERSONA, functions=functions, disciplines=[]))


def test_preferred_sectors_and_stages(js):
    assert match(js, role())["parts"]["sector"] == 15
    assert match(js, role(), company=dict(COMPANY, sectors=["solar"]))["parts"]["sector"] == 0
    assert match(js, role(), company=dict(COMPANY, stage="late"))["parts"]["stage"] == 0
    assert match(js, role(), company=dict(COMPANY, stage=None))["parts"]["stage"] == 1.5


def test_ranked_sectors_metros_and_stages_count_in_order(js):
    # Decision 39: the first choice earns full points, later ones less; place outweighs sector, and sector outweighs stage.
    ranked = dict(PERSONA, locations={"metros": ["denver", "austin-tx"], "remote": False},
                  preferences={"sectors": ["energy-storage", "solar"], "stage": ["series-a", "series-b"]})
    first, second = match(js, role(), ranked), match(js, role(metros=["austin-tx"], loc=["Austin, TX"]), ranked)
    # Each later choice 8% less (decision 42; 15% until then).
    assert first["parts"]["place"] == 20 > second["parts"]["place"] == 18.4
    solar = match(js, role(), ranked, dict(COMPANY, sectors=["solar"]))
    assert first["parts"]["sector"] == 15 > solar["parts"]["sector"] == 13.8
    b = match(js, role(), ranked, dict(COMPANY, stage="series-b"))
    assert first["parts"]["stage"] == 4 > b["parts"]["stage"] == 3.7
    weights = js.eval("HiPotRank.WEIGHTS")
    assert sum(weights.values()) == 100 and weights["place"] > weights["sector"] > weights["stage"] * 3


def test_remote_ranks_among_the_metro_areas(js):
    # The owner, 2026-12-08: remote is rankable as a metro area, by the entry "remote" in the persona's order.
    second = dict(PERSONA, locations={"metros": ["denver", "remote", "austin-tx"], "remote": True})
    remote_role = role(metros=[], loc=["Remote, US"], wp="remote")
    assert match(js, role(), second)["parts"]["place"] == 20
    assert match(js, remote_role, second)["parts"]["place"] == 18.4
    assert match(js, role(metros=["austin-tx"], loc=["Austin, TX"]), second)["parts"]["place"] == 16.8
    # A remote role in a metro area takes whichever of its places you rank higher, and says that one first.
    first = dict(PERSONA, locations={"metros": ["remote", "denver"], "remote": False})
    both = match(js, role(wp="remote"), first)
    assert both["parts"]["place"] == 20 and " · remote or Denver · " in both["why"]
    later = match(js, role(metros=["austin-tx"], loc=["Austin, TX"], wp="remote"), second)
    assert later["parts"]["place"] == 18.4 and " · remote or Austin · " in later["why"]
    # The entry alone means open to remote, even with `remote: false`.
    assert js.call("HiPotRank.normalize", first)["remote"] is True


def test_a_persona_that_only_ticks_remote_ranks_it_first_as_before(js):
    # PERSONA says remote: true without an entry: a remote role keeps full place points.
    assert match(js, role(metros=[], loc=["Remote, US"], wp="remote"))["parts"]["place"] == 20
    normal = js.call("HiPotRank.normalize", PERSONA)
    assert normal["metros"] == ["denver"] and normal["order"] == ["denver"] and normal["remoteRank"] == 0


def test_the_tab_and_the_summary_keep_remote_in_its_place(js):
    ranked = dict(PERSONA, locations={"metros": ["remote", "denver", "austin-tx"], "remote": True})
    assert js.call("HiPotRank.forTab", ranked)["locations"]["metros"] == ["remote", "denver", "austin-tx"]
    said = js.call("HiPotRank.describe", js.call("HiPotRank.normalize", ranked), LABELS)
    assert " · remote or Denver or Austin · " in said


@pytest.mark.parametrize("company,the_role,reason", [
    (dict(COMPANY, name="ACME Reactors"), role(), "a company you left out"),
    (dict(COMPANY, sectors=["fission"]), role(), "a sector you left out (nuclear fission)"),
    (COMPANY, role(pay={"min": 130000, "max": 160000, "cur": "USD", "per": "year"}), "published pay below your minimum"),
    (COMPANY, role(pay={"min": 40, "max": 60, "cur": "USD", "per": "hour"}), "published pay below your minimum"),
])
def test_hard_exclusions(js, company, the_role, reason):
    assert match(js, the_role, company=company)["excluded"] == reason


def test_an_inferred_level_counts_a_little_less_and_says_about(js):
    stated, inferred = match(js, role()), match(js, role(lvb="years", yrs=8))
    assert stated["parts"]["level"] == 15 and inferred["parts"]["level"] == 13
    assert "about Staff (asks 8+ years)" in inferred["why"]
    assert match(js, role(level="senior", lvb="years", yrs=5))["parts"]["level"] == 12   # one step off: as a stated level


def test_a_role_in_a_discipline_next_to_yours_beats_one_far_from_them(js):
    # Owner feedback 2026-11-25: test work (next to controls) and cloud software (far from it) scored the same.
    exact, near, far = match(js, role(disc=["controls"])), match(js, role(disc=["test"])), match(js, role(disc=["software"]))
    assert near["parts"]["disc"] == 10 and near["parts"]["fn"] == 15
    assert near["why"].startswith("test, next to your disciplines")      # no label for test in LABELS: the id is shown
    assert far["parts"]["disc"] == 0 and far["parts"]["fn"] == 7.5         # a different job: kind of work counts half
    assert exact["score"] > near["score"] > far["score"]
    # Only technical work is cut: a non-technical role keeps its function points when no discipline fits.
    assert match(js, role(fn="supply-chain", disc=["software"]), dict(PERSONA, functions=["engineering", "supply-chain"]))["parts"]["fn"] == 15


def test_a_company_partly_in_a_left_out_sector_is_shown_lower_not_hidden(js):
    partly = match(js, role(), company=dict(COMPANY, sectors=["fission", "energy-storage"]))
    assert partly["excluded"] is None and partly["parts"]["sector"] == 15 - 6
    assert "partly nuclear fission, a sector you left out" in partly["why"]
    assert match(js, role(), company=dict(COMPANY, sectors=["fission"]))["excluded"] == "a sector you left out (nuclear fission)"


def test_pay_a_little_under_the_minimum_is_shown_lower_not_hidden(js):
    near = match(js, role(pay={"min": 125000, "max": 180000, "cur": "USD", "per": "year"}))   # 97% of $185K
    assert near["excluded"] is None and near["parts"]["pay"] == -5
    assert "pays $125K–$180K, under your $185K minimum" in near["why"]
    assert match(js, role(pay={"min": 120000, "max": 165000, "cur": "USD", "per": "year"}))["excluded"] == "published pay below your minimum"


def test_unpublished_pay_costs_a_few_points_and_never_hides_a_role(js):
    paid, unpaid = match(js, role()), match(js, role(pay=None))
    assert unpaid["excluded"] is None and unpaid["parts"]["pay"] == -3 and paid["score"] - unpaid["score"] == 3
    assert "pay not published" in unpaid["why"]
    straddles = match(js, role(pay={"min": 160000, "max": 200000, "cur": "USD", "per": "year"}))
    assert straddles["parts"]["pay"] == -1 and straddles["excluded"] is None
    no_minimum = dict(PERSONA, preferences={})
    assert match(js, role(pay=None), no_minimum)["parts"]["pay"] == 0
    assert match(js, role(pay={"min": 90, "max": 120, "cur": "EUR", "per": "hour"}))["parts"]["pay"] == -3


def test_rank_orders_by_score_keeps_ties_in_order_and_drops_exclusions(js):
    roles = [{"id": "a", "match": {"score": 50, "excluded": None}}, {"id": "b", "match": {"score": 80, "excluded": None}},
             {"id": "c", "match": {"score": 50, "excluded": None}}, {"id": "d", "match": {"score": 99, "excluded": "a company you left out"}}]
    assert [r["id"] for r in js.call("HiPotRank.rank", roles)] == ["b", "a", "c"]


def test_the_tab_keeps_only_what_the_ranking_reads(js):
    kept = js.call("HiPotRank.forTab", PERSONA)
    assert "skills" not in kept and "notes" not in kept and "generated" not in kept
    assert js.call("HiPotRank.normalize", kept) == js.call("HiPotRank.normalize", PERSONA)


# --- The board page: the persona stays in the tab --------------------------------------------------

RANK = script_block("hipot-rank")


def test_the_ranking_block_is_pure():
    for needle in ("fetch(", "XMLHttpRequest", "sendBeacon", "Storage", "document.", "window.", "location."):
        assert needle not in RANK, needle


def test_the_persona_is_kept_in_session_storage_only_and_never_in_the_address():
    assert "var PERSONA_KEY = 'hipot-persona';" in SCRIPT
    assert set(re.findall(r"sessionStorage\.(\w+)\(PERSONA_KEY", SCRIPT)) == {"setItem", "getItem", "removeItem"}
    code = re.sub(r"//[^\n]*", "", SCRIPT)
    assert len(re.findall(r"sessionStorage", code)) == 3
    # The only localStorage key is My Roles' (decision 18); the persona never goes there.
    assert set(re.findall(r"localStorage\.\w+\((\w+)", code)) == {"MINE_KEY", "FAV_KEY"} and "var MINE_KEY = MyRoles.KEY;" in SCRIPT
    assert not re.search(r"localStorage[^;\n]*PERSONA", code)
    encode = SCRIPT[SCRIPT.index("function encodeState()"):SCRIPT.index("function decodeState(")]
    assert "persona" not in encode
    # What the tab stores is the reduced form, never the file as opened.
    assert "JSON.stringify(HiPotRank.forTab(data))" in SCRIPT
    # The one other place it goes (decision 21): the local server's persona file, and only through localApi(),
    # which does nothing unless the page is served from this machine.
    assert set(re.findall(r"localApi\('persona'(?:, '(\w+)')?", code)) == {"", "PUT", "DELETE"}
    api = SCRIPT[SCRIPT.index("function localApi("):SCRIPT.index("function startLocal()")]
    assert api.index("if (!servedLocally()) return Promise.resolve(null);") < api.index("fetch(")
    assert "function saveLocalPersona() {\n    if (localOn && personaText)" in SCRIPT


def test_persona_controls_are_on_the_board():
    for needle in ('id="persona-use">Use my persona<', 'id="persona-stop">Stop using it<', ">Persona in use<",
                   "'Why it matches: '", "text: 'Best match'"):
        assert needle in PAGE, needle
    assert "return HiPotRank.rank(rolesInOrder);" in SCRIPT
    assert "if (role.match && role.match.excluded) continue;" in SCRIPT


def test_the_pages_stated_weights_are_the_ranking_weights(js):
    """"How this board is built" gives each weight in words; they must be the numbers HiPotRank.WEIGHTS scores with."""
    weights = js.eval("HiPotRank.WEIGHTS")
    paragraph = re.search(r"Ranking for your persona.*?</p>", PAGE, re.S).group(0)
    stated = re.search(r"up to 100 points: (.*?)\. (?:Within|A role)", paragraph, re.S).group(1)
    wanted = {
        "fn": r"kind of work (\d+)", "disc": r"discipline (\d+)", "level": r"level (\d+)", "place": r"place (\d+)",
        "sector": r"a sector you prefer (\d+)", "known": r"a sector you have worked in (\d+)",
        "stage": r"a company stage you prefer (\d+)",
    }
    assert set(wanted) == set(weights)
    for key, pattern in wanted.items():
        assert int(re.search(pattern, stated).group(1)) == weights[key], key
    readme = (PAGE_README := __import__("pathlib").Path(__file__).parents[2] / "pipeline" / "publish" / "README.md").read_text(encoding="utf-8")
    score_line = re.search(r"\*\*Score out of 100\.\*\* (.*?)\(`HiPotRank", readme, re.S).group(1)
    for key, pattern in wanted.items():
        pattern = pattern.replace("a company stage you prefer", "preferred stage").replace("a sector you prefer", "preferred sector") \
            .replace("a sector you have worked in", "a sector the candidate has worked in").replace("kind of work", "Kind of work")
        assert int(re.search(pattern, score_line).group(1)) == weights[key], ("README", key)


def _persona(*disciplines):
    return dict(PERSONA, disciplines=list(disciplines), locations={"metros": [], "remote": False}, preferences={"sectors": ["energy-storage"]})


@pytest.mark.parametrize("mine", [("controls",), ("electrical",), ("test",)])
@pytest.mark.parametrize("theirs", [["firmware"], ["software"], ["software", "controls"], ["firmware", "electrical"]])
def test_software_and_firmware_roles_are_not_transferable_to_a_hardware_persona(js, mine, theirs):
    """Decision 45: a role whose first discipline is software or firmware earns nothing from a persona without it."""
    found = match(js, role(disc=theirs, metros=[], loc=[]), _persona(*mine))
    assert found["parts"]["disc"] == 0 and found["great"] is False and found["fit"]["great"] is False
    assert found["why"].startswith(("Software, not one of your disciplines", "Firmware and embedded, not one of your disciplines"))
    assert "Controls" not in found["why"].split(",")[0]


def test_a_persona_that_lists_firmware_or_software_still_matches_them(js):
    assert match(js, role(disc=["firmware"]), _persona("firmware"))["parts"]["disc"] == 25
    assert match(js, role(disc=["software", "controls"]), _persona("software"))["parts"]["disc"] == 25
    assert match(js, role(disc=["data"]), _persona("software"))["parts"]["disc"] > 0   # software and data stay next to each other


def test_a_role_led_by_a_hardware_discipline_still_counts_it_beside_firmware(js):
    electrical = match(js, role(disc=["electrical", "firmware"]), _persona("electrical"))
    assert electrical["parts"]["disc"] == 25 and electrical["why"].startswith("Electrical")
    # Firmware second, electrical first: firmware is not next to electrical any more, so a firmware persona gets no part of it.
    assert match(js, role(disc=["electrical", "firmware"]), _persona("controls"))["parts"]["disc"] == 0
