# HiPot handover: picking the project up on a new machine or account

Written 2026-11-27 so the owner and any AI assistant can restart without the old conversations. The steps below were checked from a fresh clone that day: `uv sync --locked`, the 1,036 tests, validation, screening, publishing from the seed data, and the coverage report all ran with nothing from outside the repository.

**Read in this order:**
1. this file;
2. [CLAUDE.md](CLAUDE.md), the working rules for assistants;
3. [PLAN.md](PLAN.md), the tenets and agent plan, and section 9, the owner's decisions;
4. [README.md](README.md), the commands.

## 1. Where things stand (2026-11-27)

| | |
|---|---|
| Registry | 1,404 companies screened; 1,176 listed (1,056 startups, 120 established) |
| Board | 9,175 roles at 299 companies (full run of 2026-11-26), 15 job-board readers plus a careers-page reader |
| Shared board | https://claude.ai/artifact/Qcm1YcmXWV8yuyf3L1VDdJ, republished daily at about 11:08, "anyone with the link"; pay grades public since decision 27 |
| Tests | 1,036 pass (`uv run pytest -q`, about 1 minute) |
| Pages | Board (`site/index.html`), with My Roles, persona ranking and great matches; pay ranges (`site/pay.html`); persona builder draft (`site/persona.html`) |

**Coverage by region** (`uv run python -m tools.coverage`):
- **Screened:** 82 to 98% of each region's reference list.
- **Listed:** 69 to 84%.
- **Readable, of those listed:** a job-board system or a careers page the collector can read covers 27 to 56% in each region (remote: 100%).

**Milestones** (PLAN.md section 7):

| Milestone | Status |
|---|---|
| **M0** | Done. |
| **M1**, board prototype | Met. The daily refresh has been scheduled since 2026-11-27 (section 4); its first run is 2026-11-28. |
| **M2**, persona | The in-browser persona builder draft and the ranking are built. The exit needs the owner to judge [reports/M2-ranking-check.md](reports/M2-ranking-check.md). |
| **M3**, coverage | Far past 300 companies, and the Workday reader is done. The spot-check exit ([reports/M3-spot-check-02.md](reports/M3-spot-check-02.md)) passes if the owner rules Westmag and Conifer out (they are among the open company questions below). |
| **M4**, employer side | Not started. |
| **M5**, off artifacts | Not started. |

**Paused 2026-11-30 at about 09:00 MT (internet going off). To restart:**
- **Refresh:** done. The restarted run finished on 2026-12-01 at 01:47 MT with 31,896 roles at 644 companies. Most of the rise is adjacent companies collected for the first time: SpaceX 3,221, Anduril 2,601, GE Vernova 2,130. It was published by hand with Eric's yes, as artifact version 21 ("daily 2026-12-01").
  - board.json is now 14.66 MB, close to the publish check's 15 MB limit.
- **2026-12-04:** Eric named BoxPower (Grass Valley, CA; BambooHR board `boxpower`), added through `proposals-08-owner-named-2026-12-04.yml`. The morning's refresh died silently on battery (log quiet after 10:36, battery critical at 12:35); a hand-run refresh at 17:22 collected in 47 minutes but failed validation on a ZIP-only location ("60651", country None), fixed in `pipeline/collect/locations.py`. With that one entry re-parsed, `tools.refresh --skip-collect` passed: 32,163 roles at 643 companies, published with Eric's yes as artifact version 23 ("daily 2026-12-04 (BoxPower added)"). board.json was 14.81 MB, close to the 15 MB limit; Eric's "Yes, shrink it" the same evening packed it (board_version 1: ids, addresses, grade groups and places in tables, unpacked by the page), 11.15 MB for the same 32,163 roles. Published with Eric's yes as artifact version 24 ("daily 2026-12-04, packed board (v1)"), page and data together; the public link loaded it signed out.
- **2026-12-04 evening, A2 and A1 merged:** registry-fixes-39 (decision 29 facts out of 7 companies; new `kind: clear-facts` in apply_screening), the Southeast adjacent final (207 companies; the `csp` proposal dropped as a duplicate of teijin-automotive-technologies), and registry-fixes-40 and -41 (24 job boards the probe had matched by name only belonged to other companies: cleared, or Gusto pages read by hand). A1's collector change: `--company` and `--changed-since <commit>` now merge into the raw file (`merge_runs`). The 211 added and re-boarded companies were collected (7 minutes, 313 postings) and merged; 889 postings from the wrong boards left. Board: 31,587 roles at 635 companies, 11.0 MB. Still open: the 51 Ashby name-matched boards are unaudited (A2's helper was stopped by the model's safeguards; Eric's call), and General Motors, Figure AI, Honda and others now have no board until their real ones are found.
- **2026-12-05 and 06, decisions 34 to 37:** Eric's gap-filling passes (decision 34) brought in A2's unrouted sweep (69), the re-find of held candidates (29), Mid-Atlantic (200) and New England beyond Boston (165): 3,487 companies, 3,433 listed. Each batch was collected with `--changed-since` and merged. Eric's rulings:
  - Autonomy and robotics now gives way to Aerospace and space and to Defense (35). 30 such companies had supplied 4,732 of its 6,857 roles; it now has 74 companies and 2,173 roles.
  - Out-tier companies carry no sectors (36): 321 were cleared.
  - One retry is allowed on a tool's own "rate-limited" answer (37, in CLAUDE.md).
  - The collect test that pinned a fake-clock tick failed now and then under parallel reads; it now checks against the run.
  - Board: 32,492 roles at 673 companies, 11.4 MB, published with Eric's go-ahead as artifact version 27.
  - The daily publish task (then still on the old Artifact tool; moved to the claude-artifacts tools on 2026-12-08) had published version 26 that morning. Its index.html differs only by that tool's page skeleton.
  - Later on 12-06:
    - Florida (151) and fixes 44 to 46 were merged, applied and collected: ITT's real board, the Fujifilm, Airbus and BAE York offices, Lithionics off Winnebago's ADP board, and EAM Worldwide's dead board.
    - Fixes 45 folded Turbine Kinetics into HEICO and Oceaneering Space Systems into Oceaneering International (decision 28). The supervisor deleted the two entries by hand, since apply never deletes; their run entries were dropped from `data/jobs.raw.json`. A collection with `--company` or `--changed-since` keeps run entries for companies no longer in the registry, so validation fails until they are dropped or a full collection runs.
    - Registry 3,636 companies (3,582 listed); board 33,281 roles at 686 companies, published with Eric's yes as artifact version 28 (data files only; the page was unchanged).
    - Upstate New York (132) and fixes 47 (GM, Thorlabs and Ocean Optics upstate sites) were merged, applied and collected. Registry 3,768 companies (3,714 listed); board 33,846 roles at 698 companies, published with Eric's yes as artifact version 29 (data files only). The four regional passes of decision 34 are done. The permission check refused three searches on 12-05 (Ghost Robotics' ownership, Mercury Electronics' site, Kongsberg's Johnstown site), and those three companies are held unchecked.
- **2026-12-08, decisions 38 and 39:** Eric asked for divisions of large companies and a review of match grading.
  - **Divisions (38):** a registry entry can list `divisions` (id, name, sectors, categories, tier, reason, words, places, source; one `main`), set by a `kind: divisions` fix. The tagger tags each posting with one (`pipeline/tag/division.py`: words in the title, then the text, then the US site, else main), and the board, filters and ranking use the division's facts. Registry fixes 48 gave GE Vernova eight: Gas Power (main; out, combustion), Nuclear, Hydro, Wind, Electrification Software, Grid Solutions, Power Conversion and Storage, Advanced Research. Its 2,101 postings split Gas Power 1,028 (660 of them unmarked), Grid 522, Power Conversion 181, Wind 154, Nuclear 74, Hydro 65, Research 62, Software 15. Bare segment names are not words: GE Vernova's boilerplate names all three segments. Gas Power roles leave the clean-tech default view and sit under Combustion, oil and gas.
  - **Ford Energy:** Ford is not read today (no board found; tier out), so its grid-storage division needs the scout to find Ford's board and how Ford Energy's postings are marked, and likely a collector reader for it. Asked of A2 on 2026-12-08 (registry fixes 49 or later, on its branch).
  - **Refresh:** the 12-08 run (started 08:29 MT, finished 10:03) was the first with divisions: 33,726 roles at 695 companies, and GE Vernova's roles show their division on the board.
  - **Top bar (owner, 2026-12-08: "proper tabs for each page on the top of the window", after LinkedIn's top bar):** every page opens with the same bar, a tab per page with an icon over its label (Jobs, My Roles, Companies, Pay, Persona), the open page underlined. It replaces the header links and the board's own Board / My Roles tabs. On the board, Jobs and My Roles switch the view in place and My Roles shows its count; from the other pages My Roles links to `index.html#my-roles`, which opens the view and leaves the address at once. Each page keeps its own copy of the bar; `tests/publish/test_topnav.py` keeps the copies the same. 
  - **Leads (decision 40):** `site/leads.html`, a tab in the top bar, lists companies posting contract engineering roles, with a stretched team (3+ open technical roles and a quarter or more of a recent headcount), or small but funded (50 or fewer, Series A or later or a raise in 18 months). The signals are computed in `pipeline/publish/leads.py` and ride in companies.json (`lead`, `ctr`, `tech`, `disc`, `per_head`, `raise`); the page's order is `<script id="leads-rank">`, ranked by fit when the board's persona is in the tab. First build: 231 leads (42 contract, 78 stretched, 134 small). Eric then ruled (2026-12-08) that temporary and part-time roles are not contract engineering: the contract signal now needs an engineer's role whose own title says contract, and ignores the job board's "contract" label, which the collector also gives temporary, fixed-term and seasonal work. That took the flagged roles from 115 to 13 and contract leads from 42 to 8 (202 leads in all). Contract engineering roles whose title does not say so are missed until the collector keeps temporary apart from contract, or the posting text is read for it. A2 is filling headcounts for about 388 likely leads (after Ford). The daily publish task still sends the 9 files: adding `leads.html` to it was refused by the session's permission check on 2026-12-08, so Eric adds it (the task's Edit page, as `leads.html -> C:\HiPot\site\leads.html`, and in step 3's list) or approves the change. With Eric's yes, `leads.html` and the shared build's `companies.json` (with fixes 49-54) were published by hand on 2026-12-08 as version 1796757478-7ca9 (seq 31, patch, other files kept), and the shared Leads tab works. Daily runs leave that `leads.html` in place, but will not update it until the task lists it.
  - **Scoring (39):** the score is out of 100 with fixed bands (Great 85+, Good 70 to 84, Fair 50 to 69), and only a role in the candidate's background can be Great, so Best match lists every Great first; the background test also needs a level within one step. Weights: kind of work 15, discipline 25, level 15, place 20, preferred sector 15, known sector 6, stage 4. Metro areas, preferred sectors and stages count in the candidate's order, as disciplines did; the persona page has up and down arrows for each. Details in `pipeline/publish/README.md`.
  - **Great-match gap and places (42):** Great is now the background test at 70 (not 85), ranked lists step 8% (not 15%), neighbouring sectors count as known, one level off costs 3, and a persona that lists places leaves out every role elsewhere. Overseas remote roles marked only "Remote" are caught better (a named foreign place beside it, or a European "(m/f/d)" title). Eric's own persona went from 1 Great to 12 in a scratch run (his persona and resume stayed outside the repo). Not yet on the shared board: `index.html` goes out with the next publish.
  - **Remote as a ranked place (41):** `remote` may sit among the persona's metro areas and is weighted by its position; the "Open to remote roles" box adds or removes it. Old personas with only `remote: true` rank remote first, so their scores are unchanged. The persona page's metro picker lists Remote, then states A to Z with their metro areas; `taxonomy.json` now carries `states` for it. Not yet on the shared board: it needs `persona.html`, `index.html`, `leads.html` and `data/taxonomy.json` republished, with Eric's yes (the daily run sends all but `leads.html`).
- **2026-12-14, artifacts on another account (owner: "Artifacts belong to a different account"):** the shared board artifact (`bf4057c7-…`, link `Qcm1YcmXWV8yuyf3L1VDdJ`) is owned by a different claude.ai account from the one this app's sessions now use. From this account `get_artifact` and `list_files` answer "not found", and `list_artifacts` shows none of HiPot's. So:
  - The 02:00 refresh and the local board are unaffected. The 12-14 run finished `ok` at 03:45 MT (34,869 roles at 695 companies, collect 48.2 minutes), and `tools.serve_board` served it with no errors.
  - Nothing was published on 12-14. The "hipot-daily-publish" task will fail the same way each day until it runs under the account that owns the board, or is paused.
  - Not yet on the shared link: decisions 41 and 42 and the Leads page. The last shared version is the one before them.
  - The shared build (`data/state/shared-build/`) is still made each night, ready for whichever account publishes it.
  - `site/` is a plain static site and works off artifacts: data loads from relative paths, and `window.claude.use('downloads')` is skipped when absent (exports fall back to a browser download). Moving it to another host is milestone M5 and outward-facing: Eric's call.
- **2026-12-18, national portfolio pass (decision 30) and Branch/Noon:** Eric asked (12-16) to verify Branch Energy and Noon Energy and to scan VC portfolios against the registry. Fixes 56 and 57: Branch Energy is read from its own Ashby board (0 roles today), Noon Energy's board was confirmed and its Mountain View site added. A2 read 28 fund portfolios into `data/screening/portfolios/` (Energy Impact Partners barred by robots.txt and Toyota Ventures 403, so neither was read), triaged 1,416 unmatched companies outside SOSV and checked 110: proposals 15 adds 62 of its 63 (3 core, 6 enabling, 53 adjacent; Eric: "Yes, apply both"), 3,830 companies, 3,776 listed. Only 9 of them have a checked board; many facts rest on search summaries (each entry's notes say which). Wave Lumina is out (Eric, 2026-12-27). Left: the SOSV-only companies (in triage since 2026-12-27), and re-reads of websites a usage limit cut off (Engine, Congruent, Prelude, Eclipse). The 12-18 02:00 run lost Paylocity (41 companies, HTTP 500) and iCIMS (21, HTTP 504) to vendor outages; Paylocity read fine on one retry that afternoon, iCIMS still answered 504. Board after the rebuild: 33,849 roles at 686 companies.
- **2026-12-27, cheaper workstreams and one iteration (Eric: "Look at ways to reduce the token cost of the scout and such sub experts & then run one iteration of them to update"):**
  - The rules are in CLAUDE.md, "Token budget": scripts first, `tools.blocked` instead of the 47 KB blocked list, no helpers by default, a fresh Sonnet session per iteration. A1, A3 and A4 re-read 42% fewer tokens than on 12-16 (7.9M against 13.5M).
  - Merged: A1 (iCIMS and Jobvite pages with neither postings nor a notice read as `unreadable`), A3 (title rules; 115 functions and 199 disciplines changed), A4 (Great-only filter counts, ranking text tied to `HiPotRank.WEIGHTS`, left-out count). The supervisor replaced A3's years-to-level cut-offs with 0-1/2-3/4-7/8-12/13+ (reason in `pipeline/tag/years.py`); 300 levels changed.
  - A2 ran the same day, in two sessions. Its token use: 8.3M re-read for about 815 names, against 67.8M for 1,416 companies on 12-16.
    - Boards (fixes 58, careers-probe-04): applied; 17 more companies have roles on the board, among them Astranis, Echodyne, Infleqtion and Rhoda AI.
    - SOSV: 749 names sorted, 23 looked up, 45 left unknown. `proposals-16-sosv.yml` holds ZettaJoule, Green Li-ion and Nascent Materials checked on their own sites; applied 2026-12-28 (Eric: "Add all three"), registry 3,833 companies, 3,779 listed. None shows roles yet: ZettaJoule's openings are on Gusto, which cannot be read (Eric said yes to a reader on 2026-12-28, but jobs.gusto.com answered 403 and Gusto's Acceptable Use Policy bars crawling without written consent, so none was built); Nascent lists its three as plain text; Green Li-ion lists none.
  - Decisions 43 to 45 are built (stale roles in a vendor outage, roles abroad, software and firmware). The board has 29,238 roles at 682 companies; 4,507 abroad left out.
  - **Outages:** every iCIMS company has failed since 12-18 (504, then no DNS address from this PC since 12-21), and all seven Gem companies since 12-25 (503: an outage or a block, not known). Their postings had left the raw file before decision 43, and the only local copy is from 12-07, so nothing was restored: they come back when the vendor answers. Decision 43 protects against the next outage.
  - **Left:** `fab2` and `fab2-atomic-semi` are one company listed twice (`tools.apply_screening` cannot merge entries; the roles show under `fab2`). Gillig's page is read as linking its dead Greenhouse board; the live system is SuccessFactors `gilligllc`. Amca hit the request cap at 21 of 33 roles. Fixes 58 has questions on DreamBig, Nanotronics, Panasonic Energy, International Motors and Blue Canyon (bought by MDA Space).
- **Sleep (owner, 2026-11-30: "the computer will always sleep around the 2 hour mark"):**
  - The PC uses Modern Standby and sleeps after 2 hours idle on mains power. A sleep suspends a run; the run resumes on wake, but the task's time limit keeps counting.
  - Since 2026-11-30, `tools.refresh` holds a keep-awake request while it runs (`tools/keep_awake.py`). It changes no power setting, and closing the lid still sleeps the PC.
  - Any other long job (a hand-run collection, a probe) is wrapped the same way: `uv run python -m tools.keep_awake --while-exists <file>`, or `with awake():` in code.
  - The 02:00 task wakes the PC (`WakeToRun`, set 2026-11-30 with Eric's yes). This works on mains power only: wake timers are off on battery. On battery, the run starts when the PC next wakes.
- **Scout (A2), on its branch:** the Southeast adjacent list (judging was interrupted by a usage limit); registry-fixes-39 (clear the two headcounts taken from minesnearme, and the "www." match in probe_boards); then the national portfolio and SBIR pass (decisions 30 and 31).
- **Dealroom:** stopped entirely after a second permission refusal, this time on a profile page. The supervisor ruled this pending Eric, who had allowed profile pages in decision 25.
- **Main:** d3c18f4 and later, with 2,816 companies, 2,768 listed. Everything is merged and pushed.

**In flight when this was written:**
- A full collection was running, started 2026-11-27 at 12:28. If it did not finish, run it again (section 3, step 5).
- The owner's review of great-match highlighting: four roles were flagged that are outside his background.

**Waiting on the owner:**
- the open company questions from the pivot sweep (suggested answers are in the 2026-11-25 supervisor conversation; Westmag and Conifer among them);
- judging the M2 ranking check;
- whether to keep the quarantined Techstars-sourced entries;
- whether Blue Mountain is out under the methane ruling;
- the label sheet `data/eval/labels.csv`;
- a signed-in test of the persona page on the shared link.

## 2. What lives outside the repository

Everything needed to build and run is in the private GitHub repository `ericvmoney/HiPot` (branch `main`). These things are not:

| Thing | Where | If lost |
|---|---|---|
| Collector state: first-seen dates (`seen.json`), run history (`runs.json`) and weekly careers reads (`careers.json`) | `data/state/` (ignored) | The first run on a new machine treats every role as first seen that day, so the "New" flag shows everything for 3 business days and first-seen dates restart. **To keep them, copy `data/state/` to the new machine before the first run.** |
| Your persona and My Roles, from local use | `local-data/persona.yml` and `local-data/my-roles.yml` (ignored; written by `tools.serve_board`, decision 21) | They are personal: copy them yourself to the new machine's `C:\HiPot\local-data\` and they load on the next visit. Never commit them. My Roles also exports to a file from its tab. |
| Shared board | Artifact `Qcm1YcmXWV8yuyf3L1VDdJ`, owned by Eric's claude.ai account | Only that account can update it. From a new account, publish a new artifact (section 4) and share the new link; the old link keeps its last version. |
| Old personal job hub (where the seed data came from) | Artifact `Y1umG9JQJiRcZThtTXHScE`; a snapshot sits untracked in `data/seed/raw/` (it holds one person's search profile) | Not needed: the seed import is committed as `data/seed/jobs.json`. |
| Census files for the metro regions | `data/geo/source/` (ignored), including Connecticut's planning-region crosswalk (`ct_cou_to_cousub_crosswalk.txt`, added 2026-11-28) | Needed only to rebuild the metros. The addresses are in `tools/build_metros.py`. |
| BLS wage file | `data/pay/source/` (ignored) | Needed only to rebuild the wage reference. The address is in `tools/build_wages.py`. BLS refuses scripts, so download it in a browser. |
| Recorded feed answers | `data/fixtures-live/` (ignored, about 100 MB) | Optional. A run with `--record` remakes them. |
| Generated data | `data/jobs.raw.json`, `data/jobs.json`, `site/data/*.json` | Rebuilt by a run (section 3). |
| Workstream branches and worktrees | `claude/a1-…` to `claude/a4-…` under `.claude/worktrees/`; local only, never pushed | All were merged into `main` as of commit db5069f. Nothing is lost. |
| Assistant memory and session transcripts | `~/.claude/projects/` on the old machine | The rules worth keeping are now in CLAUDE.md. The transcripts are history only. |
| The owner's own persona and resume | His own files, never in the repository | His to keep. Never commit them. |

There are no API keys or secrets in the project. The collector reads public job feeds only.

## 3. Restart on a new machine

Windows and PowerShell; the same steps work elsewhere.

1. **Install git and uv:**

   ```powershell
   winget install Git.Git
   ```

   ```powershell
   winget install astral-sh.uv
   ```

   Restart the terminal afterwards so `uv` is on PATH. uv installs Python 3.13 itself.

2. **Clone with the personal account.** Git Credential Manager asks for the GitHub sign-in on first use.

   ```powershell
   git clone https://ericvmoney@github.com/ericvmoney/HiPot.git C:\HiPot
   ```

3. **Set the commit identity** in the repository, not globally:

   ```powershell
   git -C C:\HiPot config user.name "Eric Money"
   ```

   ```powershell
   git -C C:\HiPot config user.email "ericvmoney@gmail.com"
   ```

4. **Install the dependencies and check** (from `C:\HiPot`):

   ```powershell
   uv sync --locked
   ```

   ```powershell
   uv run pytest -q
   ```

5. **Copy `data/state/`** from the old machine if you have it, then build the board: collect, tag, check, publish, serve.
   - **Collect:** all network, and the only slow step. Since 2026-12-01 (decision 33) posting details are kept between runs in `data/state/details.json.gz` and up to 8 sites are read at once. Without that file (a new machine) the first run asks every description again and takes about 3 to 4 hours awake. With it, the 2026-12-02 collect took 17.6 minutes (1,695 requests instead of 8,616); it was about 8 hours before decision 33.

     ```powershell
     uv run python -m pipeline.collect
     ```

   - **Tag:**

     ```powershell
     uv run python -m pipeline.tag
     ```

   - **Check:**

     ```powershell
     uv run python -m tools.validate --raw data/jobs.raw.json --jobs data/jobs.json
     ```

   - **Publish:**

     ```powershell
     uv run python -m pipeline.publish
     ```

   - **Serve:**

     ```powershell
     uv run python -m tools.serve_board
     ```

   Then open http://localhost:8734/. To see the page before the first collection finishes, publish from the seed data instead:

   ```powershell
   uv run python -m pipeline.publish --jobs data/seed/jobs.json
   ```

6. **In the Claude desktop app:**
   - Open `C:\HiPot` and click "Trust repository".
   - The `board` entry in `.claude/launch.json` starts the server in the browser pane.

## 4. Publish the shared board

The shared copy is built like the local one, pay grades included (decision 27), into a folder outside `site/`. `tools.refresh` does this into `data/state/shared-build/`.

```powershell
uv run python -m pipeline.publish --out <folder>\board.json
```

Publish `site/index.html` as an artifact, with these supporting files:

| Published path | Source |
|---|---|
| `data/board.json` | `<folder>\board.json` |
| `data/summaries.json` | `<folder>\summaries.json`, which must come from the same build: the page refuses a pair whose `generated_at` differs |
| `data/companies.json` | `<folder>\companies.json`, from the same build (the Companies page, decision 27) |
| `companies.html` | `site\companies.html` |
| `leads.html` | `site\leads.html` (the Leads page, decision 40; it reads `data/companies.json`) |
| `data/pay.json` | `<folder>\pay.json` |
| `data/taxonomy.json` | `<folder>\taxonomy.json` |
| `pay.html` | `site\pay.html` |
| `persona.html` | `site\persona.html` |

Declare the `downloads` capability, which the persona page and My Roles export need. The board is about 8 MB, under the 16 MB artifact limit. Once a URL exists, republish to that same URL. Sharing ("anyone with the link") is set by the owner from the page's Share menu.

### Daily refresh (owner, 2026-11-27)

There are two parts, both on the owner's PC:

1. **02:00, Windows Task Scheduler.** A task named "HiPot daily refresh" runs `uv run python -m tools.refresh` in `C:\HiPot`. It started at 08:00 until 2026-11-28 and at 05:00 until 2026-11-30.
   - **Run length:** since 2026-11-30 a run collects about 2,768 companies. Until 2026-12-01 that took about 8 hours awake (collect 442 minutes on 2026-12-01). Since decision 33 (kept details, sites in parallel) the 2026-12-02 refresh took 21 minutes in all (collect 17.6, tag 2.3). About a seventh of the kept details are refreshed each day from the second day on; the first such run, on 2026-12-04, took 47 minutes to collect (1,515 details asked, 2,949 requests) and about 51 in all, so expect 45 to 55 minutes. GE Vernova's Workday site is the longest queue (7 minutes that day). A run without `data/state/details.json.gz` takes 3 to 4 hours awake. Each company's line in the log ends with its read time, so the slowest sites show there.
   - **Standby:** keep-awake does not stop Modern Standby when the lid closes, and did not keep a run going through an idle standby on the evening of 2026-12-01 (a tag step took 4 hours). A run that finishes within the hour after the 02:00 wake avoids both. The PC slept from 2026-12-02 18:00 to 2026-12-04 10:28, so the 12-03 and 12-04 runs were missed. The 2026-12-08 02:00 run did not start at 02:00 (cause not found; the Task Scheduler event log was not readable): at 08:25 the last run was still 12-07's. It started on its own at 08:29 as a missed-start catch-up (`StartWhenAvailable`), so a late morning start is expected after such a night.
   - **The lock** is removed only by the run that holds it (`release_lock`): on 2026-12-02 a hand-run refresh past `LOCK_STALE_HOURS` removed the 02:00 run's lock when it ended.
   - **Settings:** the task's limit is 12 hours (raised from 8 on 2026-12-01), matching `LOCK_STALE_HOURS`. It wakes the PC (`WakeToRun`, owner's yes, 2026-11-30), and the run keeps the PC awake (`tools/keep_awake.py`).
   - It collects, tags, validates, publishes the local board, and makes the shared build in `data/state/shared-build/`.
   - Its result goes to `data/state/refresh-latest.json` and its log to `data/state/logs/`. A lock (`data/state/refresh.lock`) stops two runs overlapping.
   - The PC must be on and signed in. A missed start runs when the PC is next available.
2. **About 11:08, a Claude scheduled task, "hipot-daily-publish".**
   - It checks that morning's result and republishes the shared artifact from the shared build. It publishes nothing if the refresh failed, is still running, or looks broken (under 3,000 roles).
   - It runs only while the Claude desktop app is open; a missed run happens when the app next opens.
   - **Since 2026-12-14 the app is signed in to an account that does not own the board** (section 1), so this task cannot publish until it runs under the owning account.
   - **Tools (since 2026-12-08, owner's request):** it publishes with the claude-artifacts tools: `get_artifact` for the live version and read mode, `list_files`, then `publish_files` with the slug, `base_version`, `shared_live` and `artifact_title` restated unchanged, and the 9 files as in section 4. The old Artifact tool, which wrapped index.html in its own page skeleton, is no longer used. On a version conflict it stops and reports instead of retrying.
   - Its prompt is in `~/.claude/scheduled-tasks/hipot-daily-publish/SKILL.md`, which is outside the repository: copy that prompt from this section's description if the task must be recreated.

**On a new machine:**
- Register the Windows task again, with the PowerShell steps in `tools/refresh.py`'s docstring.
- Recreate the Claude task with the same steps: read `refresh-latest.json`, check it, then publish as in section 4.

To run a refresh by hand, use `uv run python -m tools.refresh`. Add `--skip-collect` to reuse the last collection. When it finishes it prints the roles and companies added since the last finished refresh; the same list ends the log, which is where the 02:00 run's list is.

## 5. Restart the workstreams

**2026-12-16:** the earlier A1 to A4 sessions were on the other claude.ai account (section 1, 2026-12-14). At Eric's request they were recreated as linked sessions under the new supervisor session, each in its own worktree: A2 with Branch Energy's board, a recheck of Noon Energy and the national portfolio pass (decision 30, Eric: "perform a scan of VC firms & some of their portfolio companies vs the company list"); A1, A3 and A4 with an orientation pass that reports and proposes next steps.

PLAN.md section 5 defines the workstreams. Start each as its own session on its own branch, with a brief that names its directory, CLAUDE.md, and what done looks like. Copy the CLAUDE.md sections on permission refusals and usage limits into every brief.

| Workstream | Owns | Where it stopped (2026-11-27) |
|---|---|---|
| **A1 collector** | `pipeline/collect/` | Readers are done for 15 job-board systems plus the careers-page reader; the Workday cap is 4,000; there is a whole-answer deadline of 120 s per request. About 100 careers pages still show no readable postings, mostly because they have no openings, only a form, or a page built by script. Next: keep fixing boards from each run's errors (`uv run python -m pipeline.collect --check-boards` lists any board in the wrong form). |
| **A2 scout** | `data/screening/` (proposals, registry fixes, reference lists per region in `universe/`) | 11 regions done. Next: the unchecked companies per region (7 to 22 each) and the sizeable companies with no careers page. |
| **A3 tagger** | `pipeline/tag/` | Role function, disciplines, level from the title or from the years asked ("about Senior"), pay from the posting text. Next: the owner's label sheet, `data/eval/labels.csv`. |
| **A4 board** | `site/`, `pipeline/publish/` | Board, My Roles, great matches, pay page and persona page. Small gap: the filter counts ignore the "Great matches only" toggle. |

**Supervisor duties:**
- merge verified branches, run `tools.apply_screening`, and push;
- run the full collection, then republish the shared board;
- record the owner's decisions in PLAN.md section 9.

## 6. Reports worth knowing

- [reports/M1-status.md](reports/M1-status.md): the Milestone 1 handover and the manual checkpoints. Its numbers are from 2026-11-24; this file is newer.
- [reports/careers-page-proposal.md](reports/careers-page-proposal.md): why and how companies' own careers pages are read.
- [reports/my-roles-scope.md](reports/my-roles-scope.md): My Roles and great matches, with the owner's answers.
- `data/screening/applied-latest.md`: what the last screening run changed.
