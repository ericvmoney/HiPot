"""The colour theme toggle: Auto, Light or Dark on the board, followed by the other pages.

The choice is the only thing it keeps: one localStorage key, 'hipot-theme', holding "light" or
"dark" (Auto removes it). The board writes it; the companies, pay and persona pages only read it.
What was checked in a real browser is recorded in the commit that added it (2026-11-30).
"""
from __future__ import annotations

import re

import pytest

from pipeline.io import ROOT

SITE = ROOT / "site"


def theme_block(name: str) -> str:
    page = (SITE / name).read_text(encoding="utf-8")
    head = page[:page.index("</head>")]
    blocks = re.findall(r'<script id="theme">(.*?)</script>', head, flags=re.S)
    assert len(blocks) == 1, name                 # in the head, so the page never draws in the other theme
    return blocks[0]


def code(block: str) -> str:
    return re.sub(r"/\*.*?\*/|//[^\n]*", "", block, flags=re.S)


def test_the_board_keeps_one_key_with_one_of_two_values():
    block = code(theme_block("index.html"))
    assert "var THEME_KEY = 'hipot-theme';" in block
    assert sorted(re.findall(r"localStorage\.(\w+)\((\w+)", block)) == [
        ("getItem", "THEME_KEY"), ("removeItem", "THEME_KEY"), ("setItem", "THEME_KEY")]
    assert "localStorage.setItem(THEME_KEY, current);" in block
    assert "current = choice === 'light' || choice === 'dark' ? choice : 'auto';" in block
    for needle in ("fetch(", "XMLHttpRequest", "sendBeacon", "document.cookie", "sessionStorage", "innerHTML"):
        assert needle not in block, needle


def test_the_board_has_the_three_choices_at_the_top():
    page = (SITE / "index.html").read_text(encoding="utf-8")
    top = page[page.index('<header class="top">'):page.index("</header>")]
    assert re.findall(r'data-choice="(\w+)"', top) == ["auto", "light", "dark"]
    assert 'id="theme-toggle" role="group" aria-label="Colour theme"' in top


@pytest.mark.parametrize("name", ["companies.html", "leads.html", "pay.html", "persona.html"])
def test_the_other_pages_only_read_it(name):
    block = code(theme_block(name))
    assert re.findall(r"localStorage\.\w+\([^)]*\)", block) == ["localStorage.getItem('hipot-theme')"]
    assert "if (kept === 'light' || kept === 'dark') document.documentElement.setAttribute('data-theme', kept);" in block
    assert block == code(theme_block("companies.html"))   # one block, the same on every page
