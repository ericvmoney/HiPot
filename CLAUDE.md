# Instructions for AI assistants working on HiPot

Workstream sessions and helpers: this file and your brief are enough; search the others only for what the brief names (see "Token budget"). A supervisor on a new machine or account: read this file first, then [HANDOVER.md](HANDOVER.md) (current state and how to restart), then [PLAN.md](PLAN.md) section 9 (the owner's decisions, numbered). These rules were learned the hard way. Before 2026-11-27 they lived only in one machine's assistant memory; they are kept here now so a new machine or account has them.

## Who decides

- **Eric Money** is the owner. He makes product, scope, company and policy decisions. Record each one in PLAN.md section 9 with the date and the reason.
- **The supervisor session** owns the contracts, integration and publishing:
  - the contracts are `schema/`, `taxonomy.yml` and `tools/apply_screening.py`;
  - publishing is the shared artifact.
- **Workstream sessions** A1 to A4 each own a directory (PLAN.md section 5) and work on their own branch.

## Standing instructions from the owner

1. **Keep the local copy current.** Keep `main` matching GitHub, with every piece of finished and verified work in it. Eric's words (2026-11-24): "Make sure that my local copy is always the latest pushed."
   - When a workstream finishes, verify the work (tests, plus the browser for page changes), merge its branch into `main`, run the tests and push. No separate question each time.
   - After data changes, also rebuild the ignored outputs (`data/jobs.json`, `site/data/board.json`).
   - Never end a turn with uncommitted supervisor work.
   - Still ask before anything destructive or outward-facing beyond that push.
2. **Ask Eric first for anything outward-facing:** a new public artifact, a change to its sharing, messages to anyone, or downloads.
3. **Commit identity:** `Eric Money <ericvmoney@gmail.com>`, set in the repository's git config. It is his personal GitHub account `ericvmoney`, never his work email. End commit messages with the assistant's `Co-Authored-By:` line.

## Rules that are not negotiable

These come from PLAN.md tenets and section 5, and from README.

- **Privacy:**
  - Real resumes and personas never enter the repository and never go to a cloud model, tests included; tests use synthetic ones.
  - If the owner shares his own persona to debug the ranking, use it only from outside the repo (for example a scratch folder), and never commit it.
  - No field anywhere scores or ranks a person: the board ranks roles for a person.
- **Data honesty:**
  - Pay is only what the employer published.
  - A role links to the company's own posting. Nothing comes from aggregators (Built In, Indeed and similar).
  - One exception, decision 12: LinkedIn, when the company's own site points there as its only listing.
- **Polite fetching:**
  - Public endpoints only, one request at a time per host, with a generic client name.
  - Stop on a block (403, 429, bot check, CAPTCHA, login).
  - Careers pages whose robots.txt disallows them are read at most weekly (decision 12b). Discovery sources follow robots.txt (decision 17).
- **A permission refusal is final.** When a session's own permission check refuses a request, stop that line of work and record it as refused. Never reach the same data another way: no browser pane, other subagent, other URL or other session. Only the owner, in that session, can approve it. Put this rule in every helper agent's brief.
- **A usage limit is a stop, not a detour.** When a tool hits its usage limit, stop and record the rest as unknown. Never fall back to curl or another fetcher.
  - One exception (decision 37): when a tool's own check answers "rate-limited" and says a later attempt is fine, one later retry with the same tool is allowed. Never a second retry, never another tool.

## How the work flows

- **Changes to the company registry** never go straight into `companies.yml`. They arrive as files in `data/screening/`, and `uv run python -m tools.apply_screening` applies them. It is idempotent and logs to `data/screening/applied-latest.md`. The file kinds:
  - `proposals-*.yml`: new companies, skipped while `status: draft`;
  - `registry-fixes-NN.yml`: sourced corrections (`kind: duplicate` with `duplicate_of` drops an entry listed twice);
  - `careers-probe-NN.yml`: boards and careers pages found by the probe.
  - Owner rulings on single companies are `OWNER_RULINGS` in `tools/apply_screening.py`, applied last.
- **Number files from main.** Before naming `registry-fixes-NN` or `careers-probe-NN`, list `git ls-tree main data/screening/` and use main's highest number plus one. Several workstreams add these files.
- **A checked board fix beats a later probe:** a sourced board fix is never overridden by a probe. Retired boards are listed once, in `RETIRED_BOARDS` in `pipeline/collect/probe_careers.py`.
- **Before reporting a commit:**
  - Run `git status --short --untracked-files=all` and check that nothing under `pipeline/` or `tests/` is left untracked. A hand-listed `git add` once broke main.
  - Then run `uv run pytest -q` and check its exit code, not a piped tail. Use `set -o pipefail` in Bash.
- **Edit code with the Edit and Write tools.** Bash heredocs, `sed -i` and generated scripts mangle backslash escapes on this setup (`\n`, `\s`, `\b` in regexes): this broke code four times. After any bulk edit, scan for control characters.
- **The page's ranking and persona rules** are pure script blocks (`<script id="hipot-rank">`, `id="my-roles"` and `id="persona-rules"`), tested from Python in V8 (`pipeline/publish/pagejs.py`). Keep them pure: no `fetch`, storage or `document`.

## Token budget for workstreams and helpers

From Eric's request of 2026-12-27, measured on the transcripts of the 12-16 round. That scout pass made 47 helpers; 71% of everything they read was `blocked-sites.yml` (88 reads of a 47 KB file), each helper cost about 55,000 tokens before doing any work, and A2's own conversation re-read about 220,000 tokens on every step.

1. **Scripts before models.** Whatever a script can answer never goes to an agent: the careers probe (`pipeline.collect.probe_careers`), the portfolio matcher, `tools.blocked check`, counts and dry runs. An agent gets only what the script left open, as a short worklist.
2. **Blocked hosts:** put the one line from `uv run python -m tools.blocked` in a helper's brief, and run `tools.blocked check` on the worklist first. Never read or paste `data/screening/blocked-sites.yml` itself. New blocks still go into that file.
3. **No helper agents by default.** A session works through its list itself. Helpers only for more than about 60 lookups, then at most 3, with at least 40 items each, and all awaited in one step: never end a turn to wait for one helper.
4. **A fresh session per iteration.** Notes and branches carry the state, not the conversation. Do not reopen an old session with a large context for new work.
5. **Model:** Sonnet for workstream sessions and helpers, Haiku for sorting by label. The supervisor's model only for judgement that a check has shown Sonnet gets wrong.
6. **Read narrowly.** This file is loaded for you. Search HANDOVER.md, PLAN.md and `companies.yml` for the lines the brief names; never read them whole. Filter command output before it reaches the conversation.
7. **Browser:** read text and run small checks in the page; at most two screenshots, at reduced scale, and only for a layout question.
8. **Write less.** Triage files list only companies that are in or unknown, with a count and a names-only line for the rest. Reports are 150 words at most, once, at the end.
9. **Check helpers from their files,** never from their reports: on 12-16 every triage helper overstated its count.

These save tokens, not checks: the privacy, honesty, fetching and refusal rules above and the tests all stand. Measure a round with the usage records in `~/.claude/projects/`.

## Machine notes (Windows)

- Use `uv` for everything (`uv run ...`); it installs Python 3.13 itself. In a fresh Bash tool shell, `uv` may not be on PATH:
  - Bash: `export PATH="$(cygpath -u "$LOCALAPPDATA")/Microsoft/WinGet/Links:$HOME/.local/bin:$PATH"`
  - PowerShell: `$env:Path = [Environment]::GetEnvironmentVariable('Path','User') + ';' + [Environment]::GetEnvironmentVariable('Path','Machine')`
- `python` in Bash may be the Store stub; do not rely on it.
- There is no Node and no `gh`.
- If a git network command hangs, Git Credential Manager is waiting on Eric's sign-in popup.
- A full collection took about eight hours awake until decision 33 (2026-12-01: posting details kept in `data/state/details.json.gz`, up to 8 sites read at once). With that file a full refresh took 21 minutes (2026-12-02); without it, 3 to 4 hours. Run it in the background, and expect it to die if the app session restarts.
- The PC always sleeps after about 2 hours idle (owner, 2026-11-30). Every long job must keep it awake: `tools.refresh` does this itself; wrap anything else with `uv run python -m tools.keep_awake --while-exists <file>`, or `with awake():` in code. A sleep suspends the job, while time limits keep counting.
- When its output goes to a log file, run it as `uv run python -u -m pipeline.collect > log`. Without `-u`, Python writes the log in 8 KB blocks, so a working run can look frozen for half an hour.
- Before judging a run stuck, compare the log's last write time with the clock.
