"""The hosts the scout never fetches, in a form short enough for every helper brief.

    uv run python -m tools.blocked                        # every host on one line, for a brief
    uv run python -m tools.blocked check amd.com https://jobs.example.com/x

data/screening/blocked-sites.yml also records what happened, when and where, and is
about six times longer than its host names. A helper needs only the names; the full
file stays the record. `check` answers for a worklist before any agent sees it, and
exits 1 when at least one address is blocked. A listed host covers its subdomains.
"""
from __future__ import annotations

import sys
from pathlib import Path
from urllib.parse import urlsplit

from pipeline.io import ROOT, load_yaml

BLOCKED = ROOT / "data" / "screening" / "blocked-sites.yml"


def hosts(path: Path = BLOCKED) -> list[str]:
    return sorted({site["host"].lower() for site in load_yaml(path)["sites"]})


def host_of(address: str) -> str:
    """The host of an address or a bare host name, without "www."."""
    host = urlsplit(address if "//" in address else f"//{address}").hostname or ""
    return host.lower().removeprefix("www.")


def blocking(address: str, listed: list[str]) -> str | None:
    """The listed host that covers this address, or None."""
    host = host_of(address)
    return next((name for name in listed if host == name or host.endswith("." + name)), None)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    listed = hosts()
    if not args:
        print(f"Never fetch these {len(listed)} hosts or their subdomains, and do not use search snippets of them: "
              + " ".join(listed))
        return 0
    if args[0] != "check" or len(args) == 1:
        print(__doc__, file=sys.stderr)
        return 2
    found = [(address, blocking(address, listed)) for address in args[1:]]
    for address, name in found:
        print(f"{'BLOCKED by ' + name if name else 'ok'}  {address}")
    return 1 if any(name for _, name in found) else 0


if __name__ == "__main__":
    sys.exit(main())
