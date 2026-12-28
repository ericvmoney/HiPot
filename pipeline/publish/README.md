# Publish step and board page

Workstream A4. The publish step writes one data file; the page in `site/` reads it.

## Build the data

```
uv run python -m pipeline.publish                      # data/jobs.json if it exists, else the seed -> site/data/board.json
uv run python -m pipeline.publish --jobs data/jobs.json
uv run python -m pipeline.publish --include-unlisted   # development only: every role, marked as such
```

The command first prints which jobs file it read, for example `Input: C:\HiPot\data\jobs.json (default: the tagged data)`. Without `--jobs` it reads `data/jobs.json` when that file exists and falls back to `data/seed/jobs.json` otherwise. A `--jobs` path that does not exist stops with an error and writes nothing.

- The jobs file and `companies.yml` are checked against the contracts first. On any failure the command exits 1 and writes nothing.
- A role reaches the file only when its company is listed (`tools.validate.is_listed`) and its function is listed in `taxonomy.yml` (`tools.validate.listed_functions`). `--include-unlisted` keeps both kinds, sets `"scope": "all"`, marks each unlisted company and each unlisted function (`"listed": false` in the taxonomy block), and the page shows a "Development build" banner and labels those role types "(not listed)". Never publish that build.
- `counts.functions` gives the number of roles per function in the file; `counts.left_out_company` and `counts.left_out_function` say why the rest were left out (a role at an unlisted company counts there, whatever its function).
- Location: the taxonomy block holds only the metros roles use (taxonomy.yml has 274), with their labels, and a `states` list of the US states roles name. Each role carries `st`, lower-case state codes from the structured `state` of its US locations or, failing that, from the location text (`pipeline/publish/states.py`: a two-letter upper-case code or a full state name after the first comma, or a text that is only a state name). A role outside every metro is still found by its state.
- The output depends only on the input. `generated_at` is copied from the jobs file, so the same input gives the same bytes.
- The shape of the board is in [board.schema.json](board.schema.json). Since board_version 1 (2026-12-04) the file is packed to stay under the 15 MB file limit: role ids, addresses, pay-grade groups and place texts are written once in tables (`pack_board` in build.py). The page's `<script id="board-pack">` and `read_board()` unpack it to that shape. Null, empty and `unknown` values are left out; the page reads a missing field as "not stated". Pay is copied as published.
- `site/data/board.json` is ignored by git. Rebuild it before serving or publishing.

## See the page

```
uv run python -m http.server 8734 --bind 127.0.0.1 --directory site
```

Then open `http://localhost:8734/`. The page is one file, `site/index.html`, with its CSS and JavaScript inline. Its only outside request is the Google Fonts stylesheet (Inter Tight and JetBrains Mono, with system fallbacks), the one stylesheet host artifact hosting allows. It fetches only `data/board.json`, by a relative address. To publish: the page, plus `data/board.json` at that same relative path.

The look follows the owner's earlier job hub: its colour tokens (light and dark), type, pill controls, outlined mono tags and card layout. Role-type tags take one of six category hues, set in CSS by `data-fn`: engineering olive; technicians and trades rust; science and field operations blue; production and supply chain ochre; quality and EHS violet; projects and product rose. In the "Company A to Z" sort, roles sit under a company heading with a count, tier and reason.

`index.html` is a complete document (doctype, `html`, `head`, `body`) so that it renders in standards mode on a plain static host. Artifact hosting wraps a page in its own document skeleton; a browser merges the nested tags, and a local copy wrapped that way rendered the same. Whether the publisher itself accepts a complete document has not been tested. If it does not, remove the `<!doctype>`, `<html>`, `<head>`, `</head>`, `<body>`, `</body>` and `</html>` lines and the charset and viewport `<meta>` lines; nothing else depends on them.

## Filter state in the address

The fragment holds the filters so a view can be shared. It uses only lower-case letters, digits and hyphens, because artifact hosting passes nothing else between the address bar and the page. Tokens are joined by `--`, which cannot occur inside a taxonomy id.

| Token | Meaning |
|---|---|
| `q-battery-pack` | Search text. Words joined by `-`. A word that is not plain `a-z0-9` is written as `0u` plus four hex digits per character. |
| `f-<id>` | Role type (function) |
| `d-<id>` | Discipline. Roles with no discipline (common outside engineering) drop out once any discipline is chosen. |
| `l-<id>`, `l-none` | Level; `none` is "not stated in the title" |
| `m-<id>`, `state-<code>`, `remote`, `elsewhere` | Metro area; US state (`state-wv`); remote roles; roles outside any metro area that are not remote |
| `s-<id>`, `s-none` | Company sector |
| `st-<id>`, `st-none` | Company stage |
| `pay-160000` | Minimum base pay |
| `paid` | Pay stated |
| `c-<company id>` | One company |
| `sort-pay`, `sort-co` | Sort order when it is not newest first |

Example: `#f-engineering--f-technician--d-power-electronics--l-staff--m-denver--remote--pay-160000`

Values within one group are alternatives; groups combine with "and". Unknown tokens are ignored and removed from the address. Every filter lists only values that occur in the data file, so the Role type and Discipline lists grow as the tagged data does.

## Location filter

One control holds Remote, "Outside any metro area", metro areas and states. Every metro area and state with roles is listed: metro areas by how many roles they have, states A to Z by name, inside a box that scrolls on its own (320px tall) with a sticky group heading and count. A "Find a place" box searches metro labels, state names and codes, and the place names of single-location roles, so "Weirton" finds the Pittsburgh region and "Texas" finds the Texas metros and the state. Ticked places always stay visible. Choices within the control combine with "or".

### Later: filters as dropdowns with checkboxes (not built)

The owner wants each long filter to become a dropdown holding checkboxes once the lists are full size. How I would build it, with no framework:

- **Control:** a button per filter (the "disclosure" pattern: `aria-expanded`, `aria-controls`) that opens a panel under it. Inside the panel, the same checkbox rows the sidebar uses today; for Location also the place search. The button shows the choice: "Location: Denver +2". It is not an ARIA listbox or combobox, because checkboxes in a panel are simpler and work with every screen reader.
- **Placement:** on desktop, a row of these buttons above the list in place of the sidebar, with the panel positioned under its button. On a phone, the same panels open full width inside the existing filter sheet.
- **Behaviour:** Escape or a click outside closes the panel and returns focus to its button; Tab moves through the checkboxes; one panel is open at a time. Ticking applies at once, as now, so the URL fragment, chips and counts need no change.
- **Code:** `buildFilters` already builds each group's option rows into one element; the panel is that element moved into a positioned container. The filter state, `runFilters` and the fragment code stay as they are.

## Pay filter

A minimum keeps a role when the top of its published range reaches the figure. It hides roles with no published pay and roles whose pay is not in US dollars. Hourly pay is compared at 2,080 hours a year. Nothing is estimated or shown that the employer did not publish.

## Ranking for a persona (Milestone 2)

The board ranks roles for a candidate's persona with plain rules, no model; it ranks roles for a person, never people. The rules live in `<script id="hipot-rank">` in `site/index.html` (`HiPotRank.normalize`, `match`, `rank`), pure functions that the tests run as they are.

- **Getting a persona.** "Use my persona" opens `persona.yml` or `persona.yml.txt` (js-yaml from cdnjs, loaded only then); "See matching roles" on the persona page hands one over in the same tab. Either way only the ranking fields are kept, in `sessionStorage` under `hipot-persona`, which the browser clears when the tab closes. Nothing goes into the address (it shows only `sort-match`) or any request. "Stop using it" removes it.
- **Score out of 100.** Kind of work 15, discipline 25 (the persona's order is the weight), level 15 (exact, one step, two), place 20, preferred sector 15, a sector the candidate has worked in 6, preferred stage 4 (`HiPotRank.WEIGHTS`; a test ties the page's text to it). Relocation (decision 42): a persona that lists places or remote leaves out every role outside them, relocating or not; only a persona with no places is not limited, and when it will not relocate an on-site role scores −10 for place. Pay never adds: with `min_base_usd`, a range starting below it costs 1 and unpublished pay costs 3.
- **Remote means remote in the US.** The board data has no country field, so a role counts as abroad when it has no US metro area or state and every place it names is another country or region (`ABROAD` in the block). Such a role gains nothing for place, remote or not (−10 if the candidate will not relocate), and its line says "outside the US". A bare "Remote" counts as US.
- **Non-technical personas.** A persona for work other than engineering, science or technician may have no discipline (as `tools/validate.check_persona`); then discipline gives every role the same 12.5 points.
- **Hidden.** Excluded companies and sectors, and published pay whose maximum is below `min_base_usd`. The persona bar says how many roles that leaves out.
- **Order.** Best match is the sort while a persona is in use; every filter still applies, and ties keep the newest-first order. Each card says why in one line: "Controls · Staff · Denver or remote · energy storage · Series A · pays $185K–$220K".

`rankRolesForPersona(rolesInOrder, candidatePersona)` is still the hook the list passes through.

## My Roles and great matches (decision 18)

**My Roles.** A tab beside the board holds the roles a candidate marks.
- **Statuses**, set by hand, each change dated: Saved, Applied, Recruiter screen, Interviewing, Offer, Accepted, Rejected, Withdrawn, No response.
- **Each entry** has an applied date, private notes, and the candidate's own order: drag by the grip, or the ↑ ↓ buttons, which also work from the keyboard and on touch screens. Ranking happens only here.
- **A snapshot** of title, company, place, published pay and posting address is kept, so an entry outlives its posting. A posting gone from the board shows "No longer listed (last seen …)".
- **The pure code** is `<script id="my-roles">` (`MyRoles.add`, `setStatus`, `move`, `moveTo`, `exportData`, `importData` …), run in V8 by `tests/publish/test_my_roles.py`.

**Marking a role.** Right-click or long-press the card, or use its ⋯ button (shown on hover and focus). The menu repeats what it replaces: Open posting in a new tab, and Copy posting link. Shift+right-click keeps the browser's own menu. When the board tab regains focus within 30 minutes of opening a role from it, a bar asks "Applied to … at …?". It never takes the focus and goes away by itself.

**On the board.**
- A card in My Roles shows its status as a tag, plus a `--mine` border (a dark value too), so color is never the only cue.
- "Hide roles in My Roles" is a filter, off by default.

**Storage.**
- `localStorage`, one key: `hipot-my-roles`. Nothing is written for a visitor who never marks a role.
- Every access is wrapped. Where storage is blocked, My Roles lasts for the tab, and the view says so.
- Never in the address; never sent anywhere.
- Export and import as YAML. On artifact hosting this needs the `downloads` capability on the board page too; the file is saved as `my-roles.yml.txt` there, and as `my-roles.yml` elsewhere.

**Match score and bands** (decision 39), only while a persona is in use.
- `HiPotRank.match()` scores a role out of 100. Weights: kind of work 15, discipline 25, level 15, place 20, preferred sector 15, a sector the candidate has worked in 6, stage 4. Pay only takes points off.
- Ranked lists count in order: the first discipline, metro area, preferred sector or stage earns full points, each later one 8% less (15% until decision 42; a floor of 40%, 50% for places). Remote may be ranked among the metro areas (decision 41).
- Software and firmware (decision 45): neither is next to any hardware discipline (`NEXT_TO` has no pair with `firmware`; software and data stay next to each other). A role whose first discipline is `software` or `firmware` earns discipline points only from a persona that lists that same discipline, and its other disciplines count for nothing: "Software Engineer, Industrial Controls" is a mismatch for a controls persona, and its line says "Software, not one of your disciplines". Such a role is never Great for a persona that does not list its first discipline.
- Level: exact 15, one step off 12, two steps off 4 (9 and 3 until decision 42); an exact level inferred from the years asked earns 13.
- Bands (decision 42): Great is a role in the candidate's background (`fit.great`: main discipline, at least 70% of the discipline points, a known sector or one next to it in `NEAR_SECTORS`, and a level within one step) scoring 70 or more; Good is any other role at 70 or more; Fair 50 to 69. Until decision 42 Great needed 85, which a strong fit seldom reached. `rank()` lists every Great first. A role outside the background still has its points above 80 counted a fifth.
- Places (decision 42): a persona that lists metro areas or remote leaves out every role outside them (`excluded: "outside the places you listed"`): unlisted metro areas, remote roles when remote is not listed, places outside every metro area and anywhere abroad, even when the persona would relocate. A persona with no places and no remote is not limited.
- `HiPotRank.great()` returns the Great roles among those the filters show. Until 2026-12-08 it was the top 2%, at most 30, each scoring 70 or more.
- Great cards get a "Great match · NN" badge and an accent left edge; Good and Fair get a quieter "Good match · NN" or "Fair match · NN" badge. Each badge's tooltip is the "why" line.
- A "Great matches only" toggle sits in the persona bar. Nothing new is stored.

**Divisions** (decision 38). A company with `divisions` in the registry carries `divs` on the board (name, tier, reason, sectors, categories), and each of its roles carries `dv`, set by the tagger (`pipeline/tag/division.py`). The board's sector and category filters, the card's tier badge and reason, and the persona ranking use the role's division instead of the whole company. The card names the division after the company ("GE Vernova · Wind"), and the company panel lists the divisions.

## Companies page (decision 27)

**`site/companies.html`** lists every listed company, hiring or not, from **`data/companies.json`**. The publish step writes that file beside `board.json` with the same `generated_at` (`companies.py`, schema in `companies.schema.json`). Each company carries:
- registry facts: categories, tier and reason, startup or established, sectors, stage, founded, headcount, parent, website, careers link;
- where it is (decision 28): `metros`, `st` and `es` ("Elsewhere in <state>") join its open roles' places, its headquarters and each office in the registry's `offices`, placed by `pipeline.geo.metro_for`, for the location filter; `rm` and `res` keep the open roles' own places for the card's "Open roles in", and `sites` lists the offices (place and kind) for "HQ: … · Offices: …";
- open roles, new roles and roles by type;
- **a pay note** from the board's market grades: above, at or below market (the median graded role more than 10% from its market), "too few to say" (fewer than 3 graded roles), or unlisted salaries (no role publishes pay). A company with no open roles has none;
- **read status:** daily; weekly (UKG and ADP listings, and careers pages whose robots.txt disallows them, per the collector's careers state); or not read automatically.

**Page rules:** filters, sort and the pay note's wording are pure functions in `<script id="company-rules">`. The page also carries exact copies of the board's `board-filters` and `favorites` blocks; the tests check they match.

**Links:**
- A company's open-roles count links to `index.html#c-<id>--cat-all`. That's every category, so an adjacent company's roles aren't hidden by the board's clean-tech default.
- The board's header and the pay page link to the Companies page.

**Favorite companies:**
- "Best fit for my persona" in the page's sort (decision 47): `CompanyRules.companyFit()` scores the company itself out of 100, hiring or not: field 50, skills 27, place 18, stage 5; a part nobody states is left out of the 100. Fields come from its sectors and from words in its description (`FIELD_WORDS`), since only clean-tech companies have sectors. On a tie, makers of equipment come first (`makesEquipment()`, from the description), then companies with matching roles. Open roles never move the score; `openings()` notes matching ones with the board's own `HiPotRank` block, copied into the page and tested to be identical. The persona comes from the tab, from local-data/ (read only) or from a file; `board.json` loads only when this sort is chosen.
- A star on the Companies page and on the board's cards, plus a "Favorite companies only" filter on the board.
- Kept in `localStorage` under `hipot-favorite-companies`, and in `local-data/favorite-companies.yml` when served locally.
- My Roles' export carries them, and its import merges them. They never go in the address.

## Leads page (decision 40)

`site/leads.html` lists companies that may want contract engineering help. It reads `data/companies.json` only; the signals ride in each company's record, computed by `leads.py`:

- **contract**: open contract engineering roles: an engineer's role (title says engineer) whose own title says contract or contractor. Temporary and part-time work is not contract engineering (owner, 2026-12-08): titles saying temp, temporary, temp-to-hire, part-time, seasonal, fixed-term or a leave cover do not count, nor do technician roles. The posting's employment type is not used, because the collector files temporary, fixed-term and seasonal work as "contract". Also not contract work: contracts as a job ("Contract Performance Manager"), contract manufacturing, internships, co-ops and SkillBridge.
- **stretched**: 3 or more open technical roles, at least 0.25 per person on staff.
- **small**: 50 or fewer staff, at Series A or later or with a raise in the last 18 months.

A headcount counts only when dated within 18 months of the build; the page shows its date and source. Without a persona the order is strongest signal first (contract postings, then stretched, then small). With the board's persona in this tab (`sessionStorage` key `hipot-persona`, read only) it is fit out of 100: discipline 45, sector 30, place 25, by the persona's order; excluded sectors and companies are left out. The order is `<script id="leads-rank">`, pure and tested in V8. The page names no person and contacts no one.

## Top bar

Every page opens with the same bar: Jobs, My Roles, Companies, Leads, Pay, Persona, an icon over each label, the open page underlined. Each page keeps its own copy; `tests/publish/test_topnav.py` keeps them the same. On the board, Jobs and My Roles switch the view in place; elsewhere My Roles links to `index.html#my-roles`, which opens the view and leaves the address at once.

## Location filter (owner's metro review, 2026-11-28)

**Order:**
- First: Remote, Outside the US, Outside any metro area, and Place not clear.
- Then states A to Z by full name. Each state's row is its filter (`state-xx`); under it come its metro areas A to Z, then "Elsewhere in <State>" (`else-xx`).
- A metro area spanning states sits under its first state only, with "also NJ, PA" (`BoardFilters.metroGroups`).

**Where each role goes:**
- A role with no metro area gets `nm` from `states.place_class`:
  - `abroad`: every place it names carries a country other than the US;
  - `us`: a US state, or the US as its country;
  - `unclear`: otherwise.
- `es` (`states.elsewhere_states`) lists its states that none of its metro areas lies in.
- **Outside the US** is `nm: abroad`, or the ranking's own text rule (`HiPotRank.abroad`). Remote roles abroad are there, not under Remote: remote means remote in the US.
- **Outside any metro area** holds US roles only.

**Companies page:** it carries the same as `out` and `es` per company, and offers the same choices.

## Keeping board.json small

The artifact limit is 16 MB per file, and the target is about 12 MB.
- **`seen`:** written only when a role has no `posted` date; the page dates a role by `posted`, else `seen`.
- **`emp`:** written only when it is not full-time.
- **Summaries in their own file**, `summaries.json`, written beside `board.json` (so `data/summaries.json` on the site):
  - each distinct text is stored once, cut to 300 characters (`SUMMARY_CHARS`) at a sentence end when one lies past 60% of that, otherwise at a word with "…";
  - a role carries `sm`, its text's index;
  - both files carry the same `generated_at`, and the page refuses a mismatched pair;
  - the page fetches the file the first time a reader opens "From the posting". Nothing else reads summaries.
- **Publishing:** `summaries.json` must be published with `board.json`.

On 2026-11-28's data (10,348 roles, shared build):
- `board.json` went from 8.9 MB to 4.2 MB, about 400 B per role;
- `summaries.json` is 2.1 MB: 7,781 distinct texts for 10,332 roles.

## Company categories (decision 23)

**Publish step.**
- Each company in `board.json` carries `cats`, from `tools.validate.company_categories`: `clean-tech` first when its tier is core or enabling, then its adjacent categories.
- `taxonomy.categories` holds the labels, with `default: true` on clean tech.
- `counts.categories` counts roles per category; a role counts once in each of its company's categories. The command prints the counts.

**Board.**
- A Category filter opens on the default categories (clean tech only); the others are one click away.
- The address says nothing for the default. It writes `cat-all` for every category, and `cat-<id>` for each ticked one.
- A company outside clean tech shows its category in place of a climate tier.
- The rules are pure functions in `<script id="board-filters">` (`BoardFilters.passes`, `tokens`, `fromTokens`, `isDefault`), run in V8 by `tests/publish/test_categories.py`.
- Ranking and great matches work over whatever is shown.

**Pay page.** It has no category filter, so `pay.json` is built from the default categories only (`categories: ["clean-tech"]`), and the page says so. A development build keeps every role.

## Saving on this computer (decision 21)

When `uv run python -m tools.serve_board` serves the board, the page also keeps the persona and My Roles in `local-data/` at the repository root.
- **Never committed:** the folder is git-ignored.
- **Persistent:** both come back after a reload or a server restart.
- **Moving the folder:** `--data PATH` or `HIPOT_LOCAL_DATA`.

**When it turns on.** The page turns local saving on only when it is served from `localhost` or `127.0.0.1` and `GET /api/local/status` answers within 1.5 s. On the shared artifact the check never runs.

**What is saved:**
- **Persona:**
  - when opened, as the file's text;
  - when handed over from the persona page, as the handed-over JSON. The board saves it on load, so `persona.html` needs nothing.
  - "Stop using it" deletes the file.
  - A tab with no persona loads the saved one.
- **My Roles:**
  - saved after each change (debounced 0.8 s), in the export's YAML;
  - merged into the browser's list on load, latest change wins.

**The server** (`tools/serve_board.py`):
- **Endpoints:** two fixed files, `persona.yml` and `my-roles.yml`.
- **Writes:** atomic, capped at 256 KB.
- **Who it answers:** 127.0.0.1 only, and only requests addressed to `localhost` or `127.0.0.1` on its own port. PUT and DELETE only from its own origin.
- **No CORS headers;** request bodies are never logged.
- **Tests:** `tests/test_serve_board.py`.

### Checking a ranking

```
uv run python -m pipeline.publish.rankcheck spikes/ollama-persona/resume_synthetic_01.txt:20 tests/publish/fixtures/resume_synthetic_02_technician.txt:10
```

It reads each resume with the persona page's own rules (or takes a persona `.yml`), checks the persona against the schema, and prints the top roles on `site/data/board.json` with their "why" lines, in Markdown. `pipeline/publish/pagejs.py` runs the pages' script blocks in V8 through the `mini-racer` dev dependency; the tests in `tests/publish/test_ranking.py` and `test_persona_rules.py` use it too. The Milestone 2 check is in `reports/M2-ranking-check.md`.

## Pay bands (`site/data/pay.json`)

The publish step also writes `pay.json` beside `board.json` (`--pay-out` to move it). The shape is in [pay.schema.json](pay.schema.json); the rules are in `pay.py`.

- **Source.** Only the roles that reach the board, and only pay their employers published in US dollars with a low end above zero. Nothing is estimated and no gap is filled.
- **Periods.** Yearly and hourly pay are separate bands and are never converted.
- **Groups.** Role group: the first discipline for engineering and science roles (`d-mechanical`), otherwise the function (`f-technician`). Level: the role's level, or `none`. Market: each metro region the role names, `remote` for remote roles, and `us` for every role in the United States. A role is outside the US only when every location it names is in another country.
- **Figures.** Median low end, median high end, median midpoint, and the count. Below 3 postings a band carries its count and no figures.

## Pay vs market grades (development builds for now)

Each role with a published US-dollar range gets a grade: its midpoint against the median midpoint of comparable published ranges, the role itself left out. Comparable means the same pay period, role group and level, in the role's first metro area (else Remote (US), else all US). If that group has fewer than 5 other postings, the comparison falls back to the same role group and level across all US; with fewer than 5 there, the role gets no grade. More than 10 percent above the median is "Above market", more than 10 percent below is "Below market", anything between is "At market". The rule is in `grades.py`.

Each graded role carries `grade` in `board.json`: the verdict, the role group and market compared with, how many other postings that group holds, their median midpoint, and the percent difference. The board shows a tag beside the pay whose tooltip and screen-reader text say exactly that, and adds a "Pay vs market" filter.

Grades are on by default. To leave them out, for example in the published artifact until the owner has reviewed them:

```
uv run python -m pipeline.publish --jobs data/jobs.json --no-grades
```

With `--no-grades` the board carries `"grades": false`, no role has a grade, and the page shows no tag, no filter and no footer note.

## Government wage reference (pay page)

When `data/pay/bls-oews-2025.json` exists (`--wages` to point elsewhere), the publish step copies into `pay.json` only what the pay page needs (`gov`): for each role group and level in the bands, the occupation and statistic to use, and for each metro market in the bands, those occupations' figures and the BLS area they come from. The rules are in `wages.py`: the supervisor's `role_to_occupation`, `manager_occupation` for manager, director and executive levels of engineering and production roles, and `level_to_statistic`. All US and Remote (US) have no figure yet. Top-coded values stay null and read "above $239.2K". These figures never enter the pay-vs-market grades.

## Persona builder (`site/persona.html`, draft)

A candidate turns a resume (PDF, Word or text, or pasted) into `persona.yml` in the browser, checks every field, and saves the file; an existing `persona.yml` can be opened, edited and saved again. Rules only, no model. The publish step writes `site/data/taxonomy.json` (ids, labels and each discipline's `covers` text, all metro areas) for it.

- Libraries load from cdnjs only when needed, pinned: pdf.js 3.11.174 (its worker file is loaded as a plain script, so pdf.js runs it on the page and starts no separate worker), mammoth 1.6.0, js-yaml 4.1.0.
- No request carries resume text. Name, email, phone, links, street address and employer names are removed before anything is kept; a file that still holds an email, phone number or link cannot be saved. Nothing is stored in the browser except, after "See matching roles", the persona's ranking fields for the board in that tab.
- The rules are in `<script id="persona-rules">` (`PersonaRules.extract`, `forSaving`), apart from the page's interface code. Role headers may be one line or two, title or employer first ("Company — Title", "Title" over "Company | dates"). Years per skill are the union of every dated role that names it; a skill named only in the skills list takes the years written beside it, else those of the roles naming a closely related skill (Stateflow from Simulink), and the review says which. A discipline gets no credit from the experience text unless two or more of its terms appear, and none at all when the candidate's work is non-technical (only a discipline named in a job title is proposed then; the list may stay empty). When the resume says the candidate will not relocate, the header city's metro area is proposed.
- Saving on artifact hosting needs the `downloads` capability (`capabilities: {downloads: true}` when publishing). That capability saves only some file types and `.yml` is not one of them, so there the file is saved as `persona.yml.txt`; a "Copy the text" button is the fallback. Elsewhere the page saves `persona.yml` through an ordinary download link.
- If the browser reports Chrome's built-in model (`LanguageModel`) as available, a button offers on-device suggestions for disciplines only. It is hidden otherwise.

### Later: filters as dropdowns (owner request, not built)
See "Later: filters as dropdowns with checkboxes" above.

## Company type and New roles

- **Company type** (decision 14). A company is listed when its climate tier is core or enabling (`tools.validate.is_listed`); the startup test only labels it (`tools.validate.company_type`: startup, established, or unchecked). Each company record carries `type`, `counts` give companies and roles by type, and the board has a Company type filter (`ct-startup`, `ct-established`) and a type tag beside the climate tier.
- **New roles** (decision 15, `fresh.py`). A role is new when its first-seen date in Mountain time falls in the last 3 business days (Monday to Friday, no holiday calendar) up to the board's generated date. Roles primed from the old hub's seed are never new, and roles found the first time a company's board is read are not new either. The first read comes from the collector's run history (`data/state/runs.json`, `--runs` to point elsewhere): the first run whose `read` list holds the company, ending at its `finished_at`. Without history for a company, it is inferred as its earliest other first-seen plus 6 hours; when both exist, the earlier one counts. Each new role carries `"new": true`; `counts.new` and `counts.new_since` feed the header stat; the board has a New tag and a New filter (`n-new`). The command prints whether it used the run history.
