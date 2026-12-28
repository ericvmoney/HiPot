"""One full refresh of the board's data, start to finish, for the daily schedule.

    uv run python -m tools.refresh              # collect, tag, validate, publish, shared build
    uv run python -m tools.refresh --skip-collect   # reuse today's data/jobs.raw.json

Steps, each a separate process, stopping at the first that fails:
  1. collect   pipeline.collect (network; about 8 hours awake until decision 33 of 2026-12-01, 17.6 minutes on 2026-12-02)
  2. tag       pipeline.tag
  3. validate  tools.validate on the raw and tagged files
  4. publish   pipeline.publish, the local board with pay grades
  5. shared    pipeline.publish into data/state/shared-build/, the copy for the shared artifact (grades included, decision 27)

Every step's output goes to data/state/logs/refresh-<date>.log, unbuffered, so the
log shows progress as it happens. The result, with the board's counts, is written to
data/state/refresh-latest.json, which the 11:00 publishing task reads (HANDOVER.md
section 4). A finished run then prints the roles and companies it added since the
last finished one (tools/added.py), on screen and at the end of the log.
A lock file stops two refreshes (or a refresh and a hand-run collection
started through this script) from writing the same files at once; a lock older than
LOCK_STALE_HOURS is taken to be left over from a run that died. While the steps run,
the PC is kept from idle sleep (tools/keep_awake.py); closing the lid still sleeps it.

Exit status: 0 when every step passed, 1 when a step failed, 2 when another refresh
holds the lock.

Scheduling it daily at 02:00 on Windows (PowerShell, as the signed-in user, no admin;
set up 2026-11-27 at 08:00, moved to 05:00 on 2026-11-28 and 02:00 on 2026-11-30; see HANDOVER.md section 4):

    $uv = (Get-Command uv).Source
    $action = New-ScheduledTaskAction -Execute $uv -Argument "run python -m tools.refresh" -WorkingDirectory "C:\\HiPot"
    $trigger = New-ScheduledTaskTrigger -Daily -At 2:00AM
    $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries `
        -ExecutionTimeLimit (New-TimeSpan -Hours 12) -MultipleInstances IgnoreNew -WakeToRun

-WakeToRun was added 2026-11-30 with the owner's yes. It wakes the PC from standby at 02:00 on
mains power; this PC's "Allow wake timers" is on for mains and off on battery.
    Register-ScheduledTask -TaskName "HiPot daily refresh" -Action $action -Trigger $trigger -Settings $settings
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

from pipeline.io import ROOT
from tools import added
from tools.keep_awake import awake

STATE = ROOT / "data" / "state"
LOGS = STATE / "logs"
LOCK = STATE / "refresh.lock"
STATUS = STATE / "refresh-latest.json"
SHARED = STATE / "shared-build"
LOCK_STALE_HOURS = 12   # the task's limit; kept while a run without the details file can take 3 to 4 hours

STEPS = [
    ("collect", ["-m", "pipeline.collect"]),
    ("tag", ["-m", "pipeline.tag"]),
    ("validate", ["-m", "tools.validate", "--raw", "data/jobs.raw.json", "--jobs", "data/jobs.json"]),
    ("publish", ["-m", "pipeline.publish"]),
    # Pay grades are public since 2026-11-27 (decision 27); the shared build is the same as the local one,
    # written outside site/ so the published files come from one finished run.
    ("shared", ["-m", "pipeline.publish", "--out", str(SHARED / "board.json")]),
]


def now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def take_lock(lock: Path = LOCK, clock=time.time) -> bool:
    """Create the lock file; False when a fresh one already exists."""
    lock.parent.mkdir(parents=True, exist_ok=True)
    if lock.exists() and clock() - lock.stat().st_mtime < LOCK_STALE_HOURS * 3600:
        return False
    lock.write_text(now(), encoding="utf-8")
    return True


def board_counts(path: Path) -> dict:
    try:
        board = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {"roles": len(board.get("roles", [])),
            "companies_hiring": len({role["co"] for role in board.get("roles", [])}),
            "generated_at": board.get("generated_at")}


def run(steps, log: Path, runner=subprocess.run) -> dict:
    """Run the steps in order into one log; the result says which passed and where it stopped."""
    result = {"started": now(), "steps": [], "status": "ok", "log": str(log.relative_to(ROOT))}
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as out:
        for name, args in steps:
            out.write(f"\n===== {name} ({now()}) =====\n")
            out.flush()
            began = time.time()
            code = runner([sys.executable, "-u", *args], cwd=ROOT, stdout=out, stderr=subprocess.STDOUT).returncode
            result["steps"].append({"step": name, "exit": code, "minutes": round((time.time() - began) / 60, 1)})
            if code != 0:
                result["status"] = f"failed at {name}"
                break
    result["finished"] = now()
    return result


def show_added(before: dict | None, after: dict | None, result: dict, log: Path) -> None:
    """Print what the run added, append it to the log and put the counts in the result."""
    if before is None or after is None:
        text = "Added roles and companies: not known, because there is no earlier refresh to compare with."
    else:
        found = added.added(before, after)
        result["added"] = {"since": found["since"], "roles": len(found["roles"]),
                           "companies_new": len(found["listed"]), "companies_newly_hiring": len(found["hiring"])}
        text = added.report(found)
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open("a", encoding="utf-8") as out:
        out.write(f"\n===== added ({now()}) =====\n{text}\n")
    # A redirected Windows console cannot print every title's characters; show "?" rather than fail.
    encoding = sys.stdout.encoding or "utf-8"
    print("\n" + text.encode(encoding, "replace").decode(encoding))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--skip-collect", action="store_true", help="reuse data/jobs.raw.json from an earlier collection")
    args = parser.parse_args(argv)

    if not take_lock():
        print(f"Another refresh holds {LOCK.relative_to(ROOT)} (started {LOCK.read_text(encoding='utf-8')}).", file=sys.stderr)
        return 2
    mine = LOCK.read_text(encoding="utf-8")
    try:
        steps = [s for s in STEPS if not (args.skip_collect and s[0] == "collect")]
        log = LOGS / f"refresh-{datetime.now().strftime('%Y-%m-%d')}.log"
        before = added.snapshot(SHARED)
        # The owner's PC sleeps after two hours idle; a sleep stalls the run (tools/keep_awake.py).
        with awake():
            result = run(steps, log)
        if result["status"] == "ok":
            result["board"] = board_counts(SHARED / "board.json")
            result["shared_build"] = str(SHARED.relative_to(ROOT))
            show_added(before, added.snapshot(SHARED), result, log)
        STATUS.write_text(json.dumps(result, indent=1), encoding="utf-8")
        print("\n" + json.dumps(result, indent=1))
        return 0 if result["status"] == "ok" else 1
    finally:
        release_lock(mine)


def release_lock(mine: str, lock: Path = LOCK) -> None:
    """Remove the lock only while it is still this run's. A run that outlived
    LOCK_STALE_HOURS may have had it taken by the next one (2026-12-02: a
    hand-run refresh ended at 02:44 and removed the 02:42 scheduled run's lock)."""
    try:
        if lock.read_text(encoding="utf-8") == mine:
            lock.unlink()
    except FileNotFoundError:
        pass


if __name__ == "__main__":
    sys.exit(main())
