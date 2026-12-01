"""Keep Windows from sleeping while a long job runs.

The owner's PC uses Modern Standby and sleeps after two hours idle on mains power
(owner, 2026-11-30: "the computer will always sleep around the 2 hour mark"). A sleep
suspends a collection for as long as the PC sleeps, and the scheduled task's 8-hour
limit keeps counting, so a run that sleeps can be stopped half done.

`awake()` holds a "system required" request (SetThreadExecutionState with ES_CONTINUOUS
and ES_SYSTEM_REQUIRED) for as long as the `with` block runs, the same request a video
player makes. It changes no power setting, lets the screen turn off, and ends when the
block or the process ends. It cannot stop a sleep the owner asks for (closing the lid,
Start > Sleep). Elsewhere than Windows it does nothing.

    uv run python -m tools.keep_awake --while-exists data/state/refresh.lock

holds the request until that file is gone, for a run that was started without it.
"""
from __future__ import annotations

import argparse
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ES_CONTINUOUS = 0x80000000
ES_SYSTEM_REQUIRED = 0x00000001


def _set_state(flags: int) -> bool:
    if sys.platform != "win32":
        return False
    import ctypes

    return bool(ctypes.windll.kernel32.SetThreadExecutionState(flags))


@contextmanager
def awake(set_state=_set_state):
    """Keep the PC from idle sleep inside the block; True is yielded when the request was taken."""
    held = set_state(ES_CONTINUOUS | ES_SYSTEM_REQUIRED)
    try:
        yield held
    finally:
        if held:
            set_state(ES_CONTINUOUS)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--while-exists", type=Path, required=True, help="hold the request until this file is gone")
    parser.add_argument("--every", type=float, default=60, help="seconds between checks of the file")
    args = parser.parse_args(argv)
    with awake() as held:
        print(f"keep-awake {'held' if held else 'not available here'} while {args.while_exists} exists", flush=True)
        while args.while_exists.exists():
            time.sleep(args.every)
    return 0


if __name__ == "__main__":
    sys.exit(main())
