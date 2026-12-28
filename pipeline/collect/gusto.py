"""Gusto job-board reader.

Gusto documents no public feed; the board is a plain web page, and so is each posting:

    GET https://jobs.gusto.com/boards/{board}        every open posting: title, place, employment type
    GET https://jobs.gusto.com/postings/{slug}       its description

The board token is the last part of the board's address, "maxwell-labs-inc-8973ec13-...": a name and the
board's id. Posting pages link their board, so a company that links single postings has a board too.

robots.txt (read 2026-12-28) allows both paths to everyone, disallows only /login/, and asks for one second
between requests; pages are asked at most every PAGE_INTERVAL seconds. Terms: Gusto's Acceptable Use Policy
(gusto.com/legal/acceptable-use, updated 2024-02-21) bars crawling its site without written consent. It is read
by the owner's decision of 2026-12-28 (PLAN.md decisions 6 and 46); --disable-reader gusto turns it off. The
reader names itself as every reader does, and a 403 or 429 stops it.

The pages carry no posting date, no department and no pay field; pay is only what the description says. The
posting id is the id that ends the posting's address, so a renamed posting keeps it.
"""
from __future__ import annotations

import re
from urllib.parse import urlsplit

from pipeline.collect import normalize
from pipeline.collect.careers import no_postings_result
from pipeline.collect.fetch import Blocked, Fetcher
from pipeline.collect.locations import parse_location
from pipeline.collect.probe_careers import refusal
from pipeline.collect.text import html_to_text

HOST = "jobs.gusto.com"
_CARD = re.compile(r'<a\b[^>]*href="(?:https://jobs\.gusto\.com)?(/postings/[A-Za-z0-9_-]+)"[^>]*>(.*?)</a>', re.I | re.S)
_ID = re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}$", re.I)
_TITLE = re.compile(r"<h3\b[^>]*>(.*?)</h3>", re.I | re.S)
_FACT = re.compile(r"<p\b[^>]*>(.*?)</p>", re.I | re.S)
_BODY = re.compile(r'</h1>\s*<div\b[^>]*>(.*?)<div class="block text-center">', re.I | re.S)


def _line(markup: str) -> str:
    return " ".join(html_to_text(markup).split())


def cards(page: str) -> list[dict]:
    """The board's postings: address, id, title, place and employment type."""
    found, seen = [], set()
    for path, body in _CARD.findall(page):
        code, title = _ID.search(path), _TITLE.search(body)
        if not code or not title or code.group(0) in seen:
            continue
        seen.add(code.group(0))
        facts = [_line(fact) for fact in _FACT.findall(body)]
        kinds = [normalize.employment_from_text(fact) for fact in facts]
        found.append({"id": code.group(0), "url": f"https://{HOST}{path}", "title": _line(title.group(1)),
                      "place": next((fact for fact, kind in zip(facts, kinds) if fact and kind == "unknown"), ""),
                      "employment": next((kind for kind in kinds if kind != "unknown"), "unknown")})
    return found


def description(page: str) -> str:
    """The posting's own markup, between its heading and the second Apply button."""
    body = _BODY.search(page)
    return body.group(1) if body else ""


def _draft(card: dict, body: str) -> dict:
    return normalize.draft(
        posting_id=card["id"],
        title=card["title"],
        url=card["url"],
        locations=[parse_location(card["place"])] if card["place"] else [],
        workplace=None,
        employment=card["employment"] if card["employment"] != "unknown" else normalize.employment_from_title(card["title"]),
        pay=None,
        posted_date=None,
        department=None,
        description_text=html_to_text(body),
    )


def read(board: str, fetcher: Fetcher) -> "list[dict] | normalize.ReadResult":
    stay = lambda url: urlsplit(url).netloc.lower() == HOST

    def ask(url: str) -> str:
        _final, page = fetcher.get_page(url, stay)
        why = refusal(page)
        if why:
            raise Blocked(f"{why} on {HOST}")
        return page

    page = ask(f"https://{HOST}/boards/{board}")
    listed = cards(page)
    if not listed:
        return no_postings_result(page, "Gusto board")
    details = normalize.Details(reuse=getattr(fetcher, "reuse", None))
    # A failed request keeps the posting from the board, without its description.
    return details.result([_draft(card, details.ask(lambda: description(ask(card["url"])), default="", key=card["url"]))
                           for card in listed])
