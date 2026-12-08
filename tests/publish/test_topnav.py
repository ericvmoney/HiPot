"""The top bar: one row of tabs, the same on every page (owner, 2026-12-08: "proper tabs for each
page on the top of the window", after LinkedIn's top bar).

Each page carries its own copy, since the pages are plain files with nothing shared at run time, so
these tests keep the copies the same: the same tabs in the same order, the same style, and the open
page marked as the current one. On the board, Jobs and My Roles switch the view in place; from the
other pages My Roles links to index.html#my-roles, which names a view and holds no filters.
"""
from __future__ import annotations

import re

import pytest

from pipeline.io import ROOT

SITE = ROOT / "site"
PAGES = {"index.html": "index.html", "companies.html": "companies.html", "leads.html": "leads.html",
         "pay.html": "pay.html", "persona.html": "persona.html"}
TABS = [("index.html", "Jobs"), ("index.html#my-roles", "My Roles"), ("companies.html", "Companies"),
        ("leads.html", "Leads"), ("pay.html", "Pay"), ("persona.html", "Persona")]


def page(name: str) -> str:
    return (SITE / name).read_text(encoding="utf-8")


def nav(name: str) -> str:
    found = re.findall(r'<nav class="topnav" aria-label="HiPot pages">(.*?)</nav>', page(name), flags=re.S)
    assert len(found) == 1, name
    return found[0]


def tabs(name: str) -> list[tuple[str, str, bool]]:
    items = re.findall(r'<a class="navitem" href="([^"]+)"([^>]*)>.*?<span>([^<]+)</span>', nav(name), flags=re.S)
    return [(href, label, 'aria-current="page"' in attrs) for href, attrs, label in items]


def style(name: str) -> str:
    found = re.findall(r"/\* Top bar: .*?/\* End of top bar \*/", page(name), flags=re.S)
    assert len(found) == 1, name
    return found[0]


@pytest.mark.parametrize("name", PAGES)
def test_every_page_has_the_same_tabs_and_marks_itself(name):
    assert [(href, label) for href, label, _ in tabs(name)] == TABS
    current = [href for href, _, on in tabs(name) if on]
    assert current == [PAGES[name]]


@pytest.mark.parametrize("name", PAGES)
def test_the_bar_comes_first_and_its_style_is_the_same_everywhere(name):
    body = page(name).split("<body>", 1)[1]
    assert body.lstrip().startswith('<nav class="topnav"')
    assert style(name) == style("index.html")


@pytest.mark.parametrize("name", PAGES)
def test_the_icons_are_the_same_everywhere(name):
    icons = re.findall(r"<svg[^>]*>.*?</svg>", nav(name), flags=re.S)
    assert icons == re.findall(r"<svg[^>]*>.*?</svg>", nav("index.html"), flags=re.S)
    assert all('aria-hidden="true"' in icon for icon in icons)


def test_the_old_header_links_are_gone():
    for name in PAGES:
        assert 'class="top-links"' not in page(name), name
        assert "Back to the job board" not in page(name), name


def test_on_the_board_jobs_and_my_roles_switch_the_view_in_place():
    board = page("index.html")
    assert 'id="tab-board" aria-current="page"' in nav("index.html")
    assert 'id="tab-mine"' in nav("index.html") and 'id="mine-n" hidden' in nav("index.html")
    assert 'role="tablist"' not in board and 'role="tab"' not in board
    assert "var MINE_LINK = '#my-roles';" in board
    assert "if (openMine) showView('mine');" in board
    assert "$('mine-n').hidden = !mine.length;" in board
    # a plain click switches in place; a modified click is left to the browser
    assert "if (event.button !== 0 || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;" in board
