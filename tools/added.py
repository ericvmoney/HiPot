"""What a refresh added to the board: the roles and companies that the previous finished refresh did not have.

    from tools.added import snapshot, added, report

`tools.refresh` takes a snapshot of its last finished build (data/state/shared-build/) before the steps run,
compares it with the new one, and prints the result. "Added" means "not in the last refresh": a role that was
off the board for a while (its company's job system was down) counts again when it comes back.
"""
from __future__ import annotations

import json
from collections import defaultdict
from pathlib import Path

from pipeline.publish.build import unpack_board


def snapshot(folder: Path) -> dict | None:
    """The roles and companies of the build in `folder`; None when there is none that can be read."""
    try:
        board = unpack_board(json.loads((folder / "board.json").read_text(encoding="utf-8")))
        listed = json.loads((folder / "companies.json").read_text(encoding="utf-8"))["companies"]
        labels = {item["id"]: item["label"] for item in board["taxonomy"]["categories"]}
        default = {item["id"] for item in board["taxonomy"]["categories"] if item.get("default")}
        return {"generated_at": board["generated_at"],
                "roles": {role["id"]: {"company": role["co"], "title": role["title"],
                                       "places": role.get("loc") or []} for role in board["roles"]},
                "companies": {item["id"]: {"name": item["name"],
                                           "categories": [labels.get(cat, cat) for cat in item.get("cats", [])],
                                           "default": bool(default & set(item.get("cats", [])))} for item in listed}}
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None


def added(before: dict, after: dict) -> dict:
    """Roles and companies in `after` and not in `before`. `hiring` are companies that had no role on the
    board before; `listed` are companies new to HiPot, whether or not they have a role."""
    roles = {key: role for key, role in after["roles"].items() if key not in before["roles"]}
    had = {role["company"] for role in before["roles"].values()}
    return {"since": before["generated_at"], "roles": roles, "companies": after["companies"],
            "hiring": sorted({role["company"] for role in roles.values()} - had),
            "listed": sorted(set(after["companies"]) - set(before["companies"]))}


def report(found: dict) -> str:
    """The additions as text: companies first, then every role under its company, clean tech first."""
    companies, roles = found["companies"], found["roles"]
    by_company: dict[str, list[dict]] = defaultdict(list)
    for role in roles.values():
        by_company[role["company"]].append(role)

    def info(cid: str) -> dict:
        return companies.get(cid) or {"name": cid, "categories": [], "default": False}

    def order(cid: str):
        return (not info(cid)["default"], info(cid)["name"].casefold(), cid)

    def named(cid: str) -> str:
        labels = ", ".join(info(cid)["categories"])
        return info(cid)["name"] + (f" [{labels}]" if labels else "")

    def count(number: int, one: str, many: str) -> str:
        return f"{number:,} {one if number == 1 else many}"

    lines = [f"Added since the last refresh ({found['since']}): {count(len(roles), 'role', 'roles')} at "
             f"{count(len(by_company), 'company', 'companies')}"]
    lines += ["", f"Companies new to HiPot: {len(found['listed'])}"]
    lines += [f"  {named(cid)}: " + (count(len(by_company[cid]), "role", "roles") if cid in by_company else "no roles read")
              for cid in sorted(found["listed"], key=order)]
    again = [cid for cid in found["hiring"] if cid not in found["listed"]]
    lines += ["", f"Companies that had no roles on the board before: {len(again)}"]
    lines += [f"  {named(cid)}: {count(len(by_company[cid]), 'role', 'roles')}" for cid in sorted(again, key=order)]
    lines += ["", f"Roles added: {len(roles):,}"]
    for cid in sorted(by_company, key=order):
        lines.append(f"  {named(cid)}: {len(by_company[cid])}")
        for role in sorted(by_company[cid], key=lambda item: (item["title"].casefold(), item["places"])):
            places = "; ".join(role["places"][:3]) + (f"; +{len(role['places']) - 3} more" if len(role["places"]) > 3 else "")
            lines.append(f"    - {role['title']}" + (f" ({places})" if places else ""))
    return "\n".join(lines)
