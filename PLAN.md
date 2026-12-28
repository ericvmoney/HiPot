# HiPot: development plan

Prepared 2026-11-23. The board is named **HiPot** (decided 2026-11-23); the other candidates and the conflict checks are in [NAMES.md](NAMES.md).

This file is the shared context for every agent working on the project. The supervisor session owns it. Agents read it; they do not edit it.

## 1. What we are building

A public job board for hardware roles (systems, electrical, mechanical, test, firmware, controls, embedded software, hardware product and program) at startups in clean tech and electrification.

Position: no existing board combines hardware discipline, climate subsector and startup stage. Hardware FYI has the disciplines but treats energy as one industry of ten; the climate boards stop at "electrical / mechanical / hardware"; the investor portfolio boards hold the right companies behind a keyword box. The survey is in [NAMES.md](NAMES.md).

Tenets, as given, with how each one constrains the build:

| Tenet | What it means in practice |
|---|---|
| Clean tech at its core | Companies are admitted through a written climate rubric, with the reason recorded. Coverage of the sector is the main product metric. |
| AI forward for candidates | A resume becomes a structured persona file. The persona drives filtering and ranking, and the candidate can read, edit and reuse it. |
| Local AI wherever possible | Resumes are processed on the candidate's machine. Cloud models only ever see public data (postings, company pages). |
| Structured manual review for employers | The tool structures evidence and enforces a scorecard. It never ranks or scores people. Automatic disqualification is limited to criteria the employer declared and the candidate answered. |
| Search needs no login | Job data ships as static files. Nothing behind search requires an account, ever. |
| Candidates are never charged | Revenue comes from employers (hosted and featured roles) and sponsorship. |
| Role filters that help | A hardware discipline taxonomy built for this audience, plus persona-based matching. |

## 2. What the existing job hub gives us

Source reviewed: the published "Super Cool Systems Job Hub" artifact and the notes in `C:\Users\ericm\Documents\Personal\Resume\05_Job_Search`.

**Reusable**

- 89 companies already wired in: 68 read automatically, 21 by hand. 513 open roles today (409 automatic, 104 manual).
- Feed mix of the automatic roles: Ashby 102 roles / 16 companies, Greenhouse 89 / 24, Lever 69 / 10, Rippling 38 / 7, the rest company-hosted pages.
- A compact pipe-delimited role format, a level classifier (senior / staff / principal / manager), pay parsing, and pay bands by role, level and market with a government-wage comparison.
- Five discipline tags (systems, electrical, mechanical, test, product) assigned from titles.
- A recruiter-style fit rubric (`Resume_Reviewer_Macro.md`): 40 required / 25 responsibilities / 15 seniority / 10 preferred / 10 keywords. Useful as the basis for the candidate-side "how would a recruiter read this" feature. Not for employer-side scoring.

**Lessons already paid for**

1. Only the company's own board tells you whether a role is open. Aggregator copies were stale within days; the first scan had 14 dead roles out of roughly 40.
2. Coverage is limited by which companies are tracked, not by how feeds are parsed. Of 5,227 postings on the tracked feeds, parsing fixes recovered about four roles; a single LinkedIn search surfaced four untracked companies.
3. Greenhouse feeds have no workplace field, so remote status has to be read from the posting text.
4. Title-only tagging is cheap and mostly right, but "controls engineer", "power systems engineer" and "firmware engineer" each pull in the wrong industry (PLC, utility studies, storage silicon).

**Gaps to close**

- The collector's code is not on this machine. I found its output and its run notes, not the scripts. It has to be rebuilt as a real repository.
- The hub is built around one person's five profiles, four metros and staff-plus level. The board needs all levels, all locations and a general taxonomy.
- The company list was chosen for fit to one search, not for climate impact. It includes rockets, defense, robotaxis and a supersonic jet. Each company needs screening against the rubric in section 6.
- Twenty-one companies are read by hand in a browser. That does not scale; they need Workday and iCIMS readers or have to be dropped.

## 3. Local AI plausibility check

Verdict: **plausible on desktop, with a fallback ladder. Not plausible as the only path on phones.** Researched 2026-11-23; figures marked (est.) are estimates, not measurements.

### In the candidate's browser

| Step | Approach | Status |
|---|---|---|
| Read the resume | pdf.js and mammoth.js, fully client-side | Works. Two-column PDFs can come out in the wrong order and scanned PDFs yield nothing, so the extracted text is shown for correction first. |
| Resume to persona | Tier 1: Chrome's built-in Prompt API (Gemini Nano), with a JSON Schema constraint | Stable for ordinary pages on desktop Chrome 148+. Needs 22 GB free disk and either more than 4 GB VRAM or 16 GB RAM. No phones. |
| | Tier 2: WebLLM with a 3B-class model and schema-constrained output | Works on Chrome, Edge, Safari 26 and Firefox on Windows. First load downloads 1.3 to 2 GB. A 3B model is the floor; 1B models echo the template. Speed on integrated graphics is roughly 5 to 15 tokens/s (est.). |
| | Tier 3: the candidate's own Ollama or LM Studio | Works, but the candidate must set `OLLAMA_ORIGINS` and accept Chrome's local-network prompt. Power users only. |
| | Tier 4: a guided form | Always works. This is the floor, and it is also the review step for tiers 1 to 3. |
| Match and rank | A 23 MB embedding model (all-MiniLM-L6-v2) in the browser against precomputed job vectors | Works. 5,000 jobs at 384 dimensions is 1.9 MB as int8. Hard filters from the persona run first. |

Small models produce output that fits the schema but can be wrong. Every tier ends in the same edit screen, and nothing is saved until the candidate confirms it.

### On the operator's machine (this laptop)

Measured 2026-11-23: Core Ultra 7 165H, 64 GB RAM, RTX 500 Ada with 4 GB VRAM, Ollama installed with models from 2.4 GB to 23 GB, Docker and git installed. `uv` and a uv-managed Python 3.13 were installed for the project in M0. Node is not installed, and the `claude` command-line tool is not on the path.

| Job | Local model | Claude |
|---|---|---|
| Fetch and normalize feeds | No model needed. Plain code. | Not needed. |
| Tag roles by discipline | Rules first. An 8 to 14B model for the ambiguous remainder is workable overnight: roughly 4 to 10 hours per 1,000 postings on CPU (est.). | Haiku 5.5 through the batch API is about $0.05 to $0.25 per 1,000 postings. |
| Screen companies for climate impact | Weak. This is multi-step judgement. | Best fit. Run as a local Claude agent that reads the company's site and writes a decision with its reason. A person approves. |
| Job vectors | `all-minilm` is already in Ollama. | Not needed. |

Two things to settle before relying on Claude for scheduled runs:

- Using a personal subscription for a product pipeline is outside what the plan terms describe as ordinary individual use. Fine for prototyping; the production pipeline should use an API key. The whole refresh would cost well under $1.
- Local Claude agents are local *execution*, not a local *model*. Anything sent to them leaves the machine. That is why they are assigned to public data only.

### On artifact hosting

Artifact pages run in a sandbox with a strict content policy. Scripts load only from a short list of CDNs. Measured on 2026-11-23 with a probe page; the full results are in [reports/M0-foundations.md](reports/M0-foundations.md).

| Need | Measured on an artifact | Consequence |
|---|---|---|
| Public search, no login | Works: static data files beside the page load. | None. |
| Reading a resume | Works: pdf.js, mammoth.js and js-yaml load; WebAssembly and workers run. | None. |
| Persona download | Works through the `downloads` capability. Plain file links do not. | Use the capability. |
| Persona upload and ranking | Works: file picker and in-page scoring. | None. |
| Model weights from Hugging Face or GitHub | **Blocked.** The page may only call its own origin. | No downloaded in-page model on artifact hosting. |
| Page calling the candidate's local Ollama | **Blocked**, same rule. | No Ollama from the page. |
| Chrome's built-in model | Not available in the desktop app. **Untested in Chrome itself.** | The one in-page route still open. |
| In-browser embedding model | Blocked for the same reason as model weights. | Rank by persona fields and keywords until M5. |
| Employer postings and applications | Works through the `db` capability, but only for people signed in to claude.ai. | Acceptable for a prototype with a handful of test employers. |

So on artifact hosting the persona builder runs as a **local companion**: a small script on the candidate's machine that serves a page from `localhost`, talks to Ollama and writes `persona.yml`. The board page then imports that file. It cannot be a bare HTML file opened from disk, because Ollama refuses requests from such a page unless its settings are changed. The resume still never leaves the machine, and the same code moves into the page once we are on our own domain. If the Chrome test passes, the built-in model becomes a second route inside the page itself.

A first run of two local models on a synthetic resume produced schema-valid personas with no identity leak, but the 3.8B model picked the wrong disciplines and neither could work out years per skill. The review screen is where the persona becomes correct, and years per skill should be computed or entered, not generated.

## 4. Architecture for the prototype

```
companies.yml ──► collector ──► jobs.raw.json ──► tagger ──► jobs.json ─┐
 (registry,        (ATS readers)                  (rules,     vectors.bin │
  climate tier)                                    then LLM)              ▼
                                                                    static board page
resume ──► persona builder (local) ──► persona.yml ──► import ──►  (filters, ranking,
                                                                     company pages)
employer intake ──► posting + declared criteria ──► review workspace (db)
```

- **Pipeline:** Python managed with `uv`, run on this machine. Deterministic code for fetching and normalizing; models only where rules run out.
- **Front end:** one static page with plain JavaScript and no build step, so the same files work on artifact hosting and on any static host later.
- **Contracts:** `schema/job.schema.json`, `schema/raw-job.schema.json`, `schema/company.schema.json`, `schema/persona.schema.json`, `taxonomy.yml`. Every agent builds against these. Only the supervisor changes them.
- **Source of truth for a role:** the company's own board. A role that leaves the feed leaves the site on the next run.

### Persona file, first sketch

```yaml
persona_version: 0
generated: {by: "webllm/Llama-3.2-3B", on_device: true, date: 2026-11-23}
disciplines: [systems, controls]          # from taxonomy.yml
level: staff
domains: [energy-storage, power-conversion, ev]
skills:
  - {name: "Simulink", years: 10, evidence: "Controllers for three mobile storage systems"}
standards: [ISO 26262, IEC 61508, UL 9540]
locations: {metros: ["Denver"], remote: true, relocate: false}
hard_constraints: {work_authorization: "US", clearance: none}
preferences: {stage: [seed, series-a, series-b], min_base_usd: 170000}
exclude: {sectors: [], companies: []}
```

No name, email or employer history is required. The file stays on the candidate's device unless they attach it to an application.

### Employer review, first sketch

1. The employer posts a role and declares up to five knockout criteria. Each must be a fact a candidate can answer directly: work authorization, on-site days, clearance, a named licence.
2. Candidates see those criteria before applying and answer them. Automatic disqualification happens only on those answers.
3. For everyone else, the reviewer gets requirements on the left and the matching resume lines on the right, extracted and quoted, not judged.
4. The reviewer completes a scorecard per candidate and records a reason for every rejection. There is no AI score and no AI ranking of people.

## 5. Agent plan

The supervisor is this session. It owns this plan, the contracts, integration, publishing and every conversation with Eric.

Two kinds of delegated work:

- **Subagent**: research, review, or a contained piece whose result comes back within the turn. Read-only by default.
- **Forked session**: a workstream that writes code, owns a directory, and ends in a branch. Started from a brief that names its directory, its inputs, and what done looks like.

| # | Workstream | Owns | Inputs | Done when |
|---|---|---|---|---|
| A1 | Collector | `pipeline/collect/`, `data/jobs.raw.json` | `companies.yml`, job schema | Greenhouse, Lever, Ashby and Rippling readers pass tests against recorded fixtures; a full run over the registry finishes with per-company error reporting; remote and location rules from the old hub are ported with tests. |
| A2 | Company scout and climate screen | `companies.yml`, `data/screening/` | Rubric in section 6, discovery sources | Each company has ATS type, board address, sector, stage, climate tier and a one-line reason. New companies arrive as proposals for approval, never straight into the registry. |
| A3 | Taxonomy and tagger | `taxonomy.yml` (proposals), `pipeline/tag/` | Raw jobs, the old hub's 513 tagged roles as a starting evaluation set | Tagger reaches agreed precision on a hand-labelled set of 300 roles; every tag records whether a rule or a model set it. |
| A4 | Board front end | `site/` | `jobs.json`, taxonomy, design tokens | Public artifact link; search and filters with no login; usable at phone width; each role links to the company's own posting. |
| A5 | Persona | `site/persona/`, `companion/`, persona schema (proposals) | Taxonomy, vectors | Resume in, `persona.yml` out, on-device; import, edit and re-export work; ranking explains each match in one line. |
| A6 | Employer side | `site/employer/`, db rules | Job schema | Intake form, declared criteria, review workspace and scorecard working for one test employer. |
| A7 | Verification | `tests/`, `reports/` | Everything | Independent checks: schema validation, link liveness sample, tagger evaluation, and a review of each branch before merge. Never reviews its own work. |
| A8 | Brand and design | `design/` | Chosen name | Design tokens, logo mark and page templates. |

**Rules for all agents**

1. One writer per directory. If a task needs a file outside your directory, ask the supervisor.
2. Contracts change only through the supervisor. Propose the change with the reason; do not work around the schema.
3. Report what was verified and how. "Tests pass" comes with the command and its output. "Not verified" is an acceptable and expected line.
4. Resumes and personas never go to a cloud model, including in tests. Use synthetic resumes.
5. Polite fetching: public feed endpoints only, one request at a time per host, identify with a generic client name, stop on a block rather than work around it.
6. No role enters the data from an aggregator or a search result.

**Sequencing**

```
M0  supervisor ─ repo, contracts, runtime, seed data, artifact spikes
M1  A1 ─┐
    A3 ─┼─► supervisor integrates ─► A7 verifies ─► publish
    A4 ─┘
M2  A5 (after the M0 spike result)      A2 runs alongside from M1 onward
M3  A2 at scale, A8
M4  A6
```

A1, A3 and A4 can run at the same time because they meet only at the schemas. A4 builds against the seed data until A1 delivers.

**Change after M0.** The sector and startup decisions leave 19 of the 89 seed companies listed (70 seed roles), with 11 more waiting on the startup test (98 roles). To reach 400 live roles in M1, the collector must read every hardware role at every level, and A2 must run a first pass during M1: screen the pending and unplaced seed companies, then add companies from investor portfolio boards until about 100 are listed. This is proposed, not yet agreed.

**M1 division of work (started 2026-11-24).** The workstreams meet at three files:

- **Collector (A1)** writes `data/jobs.raw.json` to `schema/raw-job.schema.json`: every posting on a board, hardware or not, with locations, metros, workplace, pay the feed carries as data, and the posting text. It collects companies whose tier is core or enabling and whose startup status is `in` or `review`, so pending companies are ready the day they are decided.
- **Tagger (A3)** turns that into `data/jobs.json` to `schema/job.schema.json`: it adds a function, disciplines, level, pay found in the posting text and a summary. It keeps every role.
- **Board (A4)** owns `site/` and `pipeline/publish/`, which joins `jobs.json` with the listed companies into the one data file the page loads. A role reaches that file only when its company is listed (core or enabling, startup `in`) and its function is listed in `taxonomy.yml`.

**Role functions (taxonomy version 1, 2026-11-24).** At Eric's request the board covers the range of roles at hardware companies, not only engineers. Every role has one function: engineering, science, technicians, skilled trades, production and plant operations, supply chain, quality and compliance, environment health and safety, projects and programs, field and asset operations, or product and design. Those are listed. Corporate functions (sales and business development, marketing, finance and legal, people and administration, IT) are tagged but not listed; each is one `listed:` line in `taxonomy.yml` to change. Product and program moved from disciplines to functions, and disciplines gained data, nuclear and plasma, optics, civil and structural, and aerospace.
- **Scout (A2)** writes proposals to `data/screening/` only. The supervisor applies approved ones to `companies.yml`.

## 6. Climate rubric

| Tier | Rule | Examples from the current list |
|---|---|---|
| **Core** | The main product directly cuts emissions or electrifies something that burns fuel. Fusion and fission count: clean energy, though not renewable. | Form Energy, Antora, Redwood, Peak Energy, ChargePoint, SPAN, Fervo, Electric Hydrogen, AtmosZero, Rondo, Mainspring |
| **Enabling** | Electric by design and plausibly displaces a dirtier alternative, but emissions are not the purpose. Includes electric aviation for civil use. | Scout, Aptera, Archer, Lightship |
| **Out** | Fossil extraction or expansion, weapons, or no credible climate case. Also out by decision: autonomous vehicles, general robotics, data-center power, space, and electric aviation built for military or DoD customers. | Ursa Major, Boom Supersonic, Zoox, Nuro, Kodiak, Crusoe, ON.energy, most defense and space |

Listed: Core and Enabling, each labelled. A company that passes the rubric must also pass the startup test in section 9.

Borderline cases the screen must decide one by one, with the reason recorded: an electric aircraft maker with both civil and defense programs; a drone delivery company (robotics, or electric aviation?); a company whose product is clean but whose main customer is data centers.

## 7. Milestones

| | Goal | Exit test |
|---|---|---|
| **M0** Foundations (done 2026-11-23) | Repository, contracts, runtime installed, old hub data imported as seed, two artifact spikes (model weights; local Ollama). | Spike results written down; seed `jobs.json` validates against the schema. Met: see [reports/M0-foundations.md](reports/M0-foundations.md). |
| **M1** Board prototype | Collector over the automatic feeds, tagger, static board on an artifact. | Public link, no login, 400+ live roles, filters for discipline, level, location, sector, stage and pay, refreshed daily. |
| **M2** Persona | Resume to `persona.yml` on-device; import and ranking. | A synthetic resume produces a valid persona without a network call carrying resume text; the top 20 ranked roles are sensible to a human reader. |
| **M3** Coverage | Registry from 89 to 300+ screened companies; Workday reader. | Each company has a tier and reason; spot check of 30 finds no "Out" company listed. |
| **M4** Employer side | Intake, declared criteria, review workspace. | One test employer runs a role end to end with three synthetic candidates. |
| **M5** Off artifacts | Own domain, static host, small API, payments. | Search works signed out on a phone; persona builder runs in-page. |

## 8. Risks

| Risk | Effect | Response |
|---|---|---|
| Artifact sandbox blocks model downloads | No in-page persona builder in the prototype | Local companion in M2; in-page at M5. Tested in M0. |
| Small on-device models invent persona fields | Bad matches, lost trust | Schema constraint, evidence line per skill, mandatory review screen. |
| Phones cannot run the model | Half of visitors get the form only | The form is a first-class path, and a persona made on desktop imports on a phone. |
| Feed terms of use | A company or ATS objects to listing | Public endpoints only, link to the original posting, remove on request, employer opt-out. Needs a legal read before M5. |
| Several job-board vendors' terms prohibit automated reading (Rippling, BambooHR, SmartRecruiters, Breezy, iCIMS (terms of use cover its subdomains and bar any robot), Jobvite (terms of use, updated 2021-02-23, bar scraping; they name www.jobvite.com, not its jobs.jobvite.com career sites), Gusto (Acceptable Use Policy, updated 2024-02-21, bars crawling without written consent; read by decision 46), UKG UltiPro (terms page answered 403; quoted as barring robots and scrapers; the list request is robots-disallowed, read weekly by decision 24), ADP Workforce Now (adp.com/legal.aspx sections 3 and 10; robots.txt redirects to a sign-in page; public career-center listings read weekly by decision 24), and possibly Workday (site terms bar scraping; whether they cover myworkdayjobs.com careers sites is not verified)), and so do LinkedIn's (User Agreement section 8.2 items 2 and 13; Crawling Terms item 1; robots.txt disallows all unnamed clients); read anyway by decisions 6 and 12, and careers pages whose robots.txt disallows them are read weekly | Rippling or a company objects; access is blocked | Slow, polite requests; stop on any block; ask the affected companies for permission or read them by hand before launch. Needs the same legal read. |
| Coverage stalls at the hand-read companies | Large employers missing | Workday and iCIMS readers in M3; otherwise leave them out and say so. |
| Subscription terms for scheduled runs | Pipeline interrupted | Move scheduled Claude work to an API key before anything public depends on it. |
| Climate tiering is contested | Credibility | Publish the rubric and the reason per company. |

## 9. Decisions

Decided by Eric on 2026-11-23:

1. **Name.** HiPot.
2. **Gray-zone sectors.** In: fusion and fission; electric aviation that is not military or DoD. Out: autonomous vehicles, general robotics, data-center power, space. ("Fusion + Fusion" meant fusion and fission; confirmed 2026-11-24.)
3. **Startup definition.** Under 1,000 employees, and typically under 10 years old. Headcount is the hard line; age is a guide, so an older company under 1,000 people is flagged for a decision, not dropped automatically. This drops Rivian, Lucid, Tesla, Ford, Eaton, Cummins and Schneider. Redwood and Form Energy are near the headcount line and need a current figure.
4. **Runtime.** `uv` and Python may be installed on this machine.

Decided by Eric on 2026-11-24:

5. **Role scope.** Cover the variety of roles at hardware companies, not only engineers (taxonomy version 1, section 5). Later the same day: corporate roles (sales, marketing, finance and legal, people and administration, IT) are brought in too, so every role type is listed.
6. **Rippling.** Read Rippling boards (Aptera, AtmosZero, Torus), although Rippling's job-board documentation is behind a sign-in and its User Terms (section 2.2) prohibit automated extraction for use outside its services. Requests are spaced 6 seconds apart and stop on a 403 or 429. Recorded as a known risk in section 8. Later the same day, BambooHR likewise: Eric chose to switch its reader on although its Terms of Service (section 4.2, updated 2026-09-18) bar copying content with a robot or other automated device. Standing rule from then on (Eric, 2026-11-24, "Yes, all of them"): any job-board reader whose vendor's terms forbid automated reading is switched on as well (so far SmartRecruiters, whose SAP API policy bars scraping and whose robots.txt admits only LinkedIn's crawler, and Breezy). Each such vendor and its clause is listed in the section 8 risk row, every reader can be switched off with one option if a vendor or company objects, and all of them go into the legal read before public launch. SmartRecruiters too: its robots.txt admits only LinkedIn's crawler and the collector session's permission check refused the first live trial, but Eric allowed it on 2026-11-24 ("Allow it"). Requests to it are spaced at least 6 seconds apart and stop on any 403 or 429.

7. **Geography.** United States, every metropolitan area plus remote. Built 2026-11-24 from the Census Bureau's July 2023 delineations: 274 metro regions (162 combined statistical areas and 112 metropolitan areas outside any), with plant towns and suburbs placed by county (`tools/build_metros.py`, `pipeline/geo.py`). A role outside every metro is still found by state. Connecticut is not yet mapped: the 2023 delineations use its new planning regions, which the 2020 town files do not.

8. **Company screening rulings** (answers to `data/screening/decisions-needed.md`; applied by `tools/apply_screening.py`, change log `data/screening/applied-01.md`):
   - A1. Drone delivery is electric aviation (Zipline, Wing in).
   - A2. Clean products sold mainly to data centers are in for now (VEIR, Torus, Noon, the fission companies and others). Not ideal; to revisit. Products that run mainly on natural gas, and computing itself, stay out.
   - A3. Defense business is fine so long as it is not the company's primary or only business (Xcimer, Pacific Fusion, Pyka, Pivotal, Regent in; Antares, H3X, Odys, Whisper, Elroy out).
   - A4. Archer is in, despite about 1,160 employees.
   - A5. Purely autonomous cars are out; transit-oriented autonomous electric vehicles are in (Glydways, Parallel Systems).
   - A6. Robots built only to deploy solar are in for now. A6b. Mine operators are out (Mariana Minerals); so is survey and exploration equipment for mining (Voluna, 2026-11-25). Processors and recyclers of battery metals stay in.
   - A7. Mainspring is excluded for now (mostly natural gas today). A8. SENS is in.
   - B1. Age is a guide, not a rule: older companies under 1,000 people are in.
   - B2. Borderline headcount is included (Form Energy, Redwood, Commonwealth Fusion Systems). Applied as about 25 percent over the line at most; Scout Motors (Volkswagen subsidiary, about 1,250 and growing to 4,000), ChargePoint (1,440) and Atoms (2,000) stay out.
   - B3. A company with no headcount figure is included.
9. **Git commits** in this repository use Eric's personal GitHub account (ericvmoney, ericvmoney@gmail.com).

10. **Startup definition** (agreed 2026-11-24, with the cap raised from the proposal's 1,000 to 4,000). A company is a startup when it is:
    - **independent:** not a subsidiary or division of a company at or above the cap (owners recorded in `companies.yml` as `parent`);
    - **under 4,000 people** on the latest dated figure, with about 25 percent tolerance (up to 5,000), and in when no figure exists;
    - **still growing like a startup:** at least one of founded within the last 15 years, an equity raise within the last 5 years (`last_raise`), or public for less than 5 years (`ipo_year`). Where those facts are missing, a private venture-stage company is included and a public one is not.
    - Applied by `startup_test()` in `tools/apply_screening.py`; an owner ruling by name still wins (Archer). This supersedes the age guide (B1) and the borderline rule (B2). First effect: TerraPower and Invenergy in; SENS, Wing, Solid Power and Lightbridge out, pending the scout's facts on owners, raises and listing years.
    - Reviewed once a quarter; a company that crosses a line gets a quarter's notice on the board before it leaves.
11. **Blocked discovery sources** may be read in the desktop app's built-in browser at a person's pace (Eric, 2026-11-24). No CAPTCHA, bot challenge, login or paywall is ever passed; such sources are listed for Eric to open. Job postings still come only through the collector's readers.

12. **Careers-page reader** (Eric, 2026-11-24): the collector's proposal (`reports/careers-page-proposal.md`) is accepted and the reader is to be built, with two exceptions.
    - Where a company's own site sends candidates to LinkedIn as the only place its jobs are posted, the reader follows that link and lists those postings; the link then goes to the company's posting on LinkedIn. Other aggregators stay excluded, and no sign-in or bot check is ever passed.
    - robots.txt is not taken at face value: pages are still read, at a reduced frequency.
13. **Sectors** (Eric, 2026-11-24):
    - In: recycled and bio-based materials; water treatment and measurement.
    - Out: data-center companies of any kind (equipment, cooling, computing, building or running data centers), except energy-sector companies (generation, storage, grid equipment) that sell to data centers. Applied in `tools/apply_screening.py`: Atomic Machines, Karman Industries and Panthalassa out; VEIR, Amperesand, Spinor, ON.energy and the generation companies stay in.
14. **Established companies** (Eric, 2026-11-24): older and larger companies are accepted once the board can filter by company type. The listing rule becomes the climate tier alone, and the startup test becomes a label (startup or established) with a filter on the board; the registry then expands to include more established climate companies. Until the filter ships, the published board keeps the startup-only rule.
15. **New roles** (Eric, 2026-11-24): a "New" flag and filter for roles first seen in the last 3 business days.

16. **Methane monitoring** (Eric, 2026-11-25): excluded. Leak detection and measurement sold to oil and gas (Earthview, LongPath, Project Canary, TrelliSense) is out; companies that capture, destroy or prevent methane (landfill gas, oxidizers, Blue Mountain's compressors, Alga's cattle feed) stay in.
17. **Discovery sources and robots.txt:** the scout removed sources read against their robots.txt (the CEC Energize Innovation database, which bars AI agents by name, and Built In's paged lists) from the reference lists. About 40 registry companies first found only through them stay in the registry, since their facts come from other sources; the owner may decide otherwise. From now on discovery sources follow robots.txt unless the owner extends decision 12b to them.
18. **My Roles and great matches** (Eric, 2026-11-25; scope in reports/my-roles-scope.md):
    - My Roles tracks the roles a candidate marks, with statuses set by hand. Ranking happens only within My Roles.
    - The statuses are as scoped, Saved included.
    - The "Applied to X?" bar on return is in.
    - My Roles is kept in this browser's `localStorage` for now, with export and import. It will move to account data once accounts exist; search itself stays login-free.
    - Great-match highlighting works only while a persona is loaded in the tab. The persona stays tab-only.
19. **Persona ranking** (Eric's feedback, 2026-11-25):
    - Disciplines next to the persona's earn part credit, and a far-off technical role gets half the kind-of-work points.
    - A left-out sector hides a company only when it is all the company does.
    - Pay up to 10% under the minimum is shown, a few points lower.
    - A great match must also be squarely in the candidate's background (owner feedback, 2026-11-27):
      - the role's main discipline is one of the persona's, and it earns at least 70% of the discipline points;
      - its company works in a sector the persona knows (domains), not only one it prefers.
21. **Local data folder** (Eric, 2026-11-27):
    - When the board runs on the owner's machine through `tools.serve_board`, the persona and My Roles are also saved to `local-data/` in the repository folder. That folder is git-ignored and never committed. They come back when the page is reloaded or the server restarts.
    - The local server only listens on 127.0.0.1 and only accepts requests from its own page.
    - The shared artifact is unchanged: the persona stays in the tab, and My Roles stays in the browser.
30. **National portfolio pass** (Eric, 2026-11-30; scope in reports/scout-discovery-scope.md):
    - After the Southeast adjacent list, A2 reads each investor's and accelerator's portfolio once into a national index, `data/screening/portfolios/`. The index is matched against the registry, and new companies go through the usual identity pass and are routed to regions by HQ and offices.
    - The hard-tech investors never read for the adjacent lists come first. The index is re-read monthly, reporting only new entries.
    - Robots.txt rules apply (decision 17). Shield Capital (it bars Anthropic agents) and Techstars (it refused us) stay out.
31. **SBIR and STTR awards from USAspending.gov** (Eric, 2026-11-30):
    - sbir.gov blocks scripted requests. The scout may read the same federal awards from USAspending.gov's official API, a separate government system built for programmatic use.
    - This is not a workaround of a permission refusal. If USAspending itself blocks or refuses, stop as usual.
32. **SEC Form D** (Eric, 2026-11-30):
    - Eric will give a contact address for SEC's client rule; sec.gov answered 403 to a generic client name.
    - Not started until he gives it. Never use his personal or work email by default.
    - SEC's fair-access limits apply, and bulk files are downloads that need his approval.
33. **A faster collection** (Eric, 2026-12-01: "Build both"; goal: a full refresh in under an hour):
    - A collect took about 7.4 hours awake (2026-12-01): 8,616 requests one at a time, about 7,300 of them re-asking descriptions of postings already held (110 postings were new that day).
    - **Kept details** (`pipeline/collect/reuse.py`): a posting's description request is reused for up to 7 days. Boards' lists are still read every run, so new postings are asked at once and gone ones leave the same day. About a seventh of the kept postings are refreshed each run. An employer's edit to a posting's text or pay can show up to 7 days late. `--no-reuse` asks everything again.
    - **Sites in parallel** (`pipeline/collect/fetch.py`, `run.py`): up to 8 site groups are read at once. The rule becomes one request at a time per site, where a site is a registrable domain, so every company host of one vendor (all Workday tenants, all BambooHR companies) counts as one site. Spacing, timeouts, block and 429 rules are unchanged.
    - Each company's line in the collect log now ends with its read time in seconds.
34. **Filling the registry's gaps** (Eric, 2026-12-05, given in A2's session and relayed by A2; his words: "94 held candidates: Re-find through other sources & then add / 28 unconfirmed names: Run identity check / Yes run those new regional passes"):
    - Reason: BoxPower, a core company, was missing until Eric named it (2026-12-04), and the unrouted sweep left candidates held or unconfirmed.
    - **94 held candidates:** A2 re-finds each through other sources (the company's own site, filings, press) and adds those that check out, through `data/screening/proposals-*.yml` as usual.
    - **28 unconfirmed names:** each goes through the usual identity check before it can be proposed.
    - **New regional passes:** Mid-Atlantic (PA, MD, DE, DC), New England beyond Boston, Florida and upstate New York.
    - Robots.txt (decision 17), blocked sites and the stop-on-refusal rule apply as everywhere. Added companies are collected with `--changed-since`; republishing still needs Eric's yes.
35. **Autonomy gives way to Aerospace and Defense** (Eric, 2026-12-05: "Quite a lot of space & defense companies are showing up under the autonomy filter. This is wrong."; he chose "Aerospace and Defense win"):
    - A company tagged Aerospace and space or Defense is not also tagged Autonomy and robotics. Autonomy keeps self-driving road vehicles and ground, industrial, warehouse, field, marine and humanoid robots; drones, aircraft and space robots go under Aerospace and space.
    - Why: 30 companies with both tags supplied 4,732 of Autonomy's 6,857 roles (Anduril 2,603, Shield AI 702, Saronic 324). Civilian drone makers such as Zipline and Wing leave Autonomy too.
    - `tools/apply_screening.py` drops the Autonomy tag (95 registry companies on 2026-12-05) and `tools.validate` rejects a registry that holds both (`CATEGORY_YIELDS`).
36. **No sectors outside clean tech** (Eric, 2026-12-06, choosing "Clear on apply"):
    - Sectors are clean-tech sectors, so a company whose climate tier is out has none; it is listed by its categories. `tools/apply_screening.py` clears them after owner rulings, and `tools.validate` rejects them.
    - Why: A2 found the regional lists keeping auto-filled sectors on adjacent companies (Wilcox Industries "fusion", TURBOCAM "geothermal"). 321 companies carried them, and sectors feed the persona ranking (8 points for a preferred sector; an excluded one hides the company).
    - This also clears the sectors three earlier owner rulings gave out-tier companies: Atomic Machines, Karman Industries and Panthalassa.
37. **A tool's own rate-limit answer** (Eric, 2026-12-06, choosing "One retry with the same tool"):
    - When a tool's own check answers "rate-limited" and its message says a later attempt is fine, one later retry with the same tool is allowed. Never a second retry, never another fetcher (curl, browser, other agent). Otherwise a usage limit is still a stop.
    - Facts A2's New England helpers gathered with one such retry stay.
38. **Divisions of large companies** (Eric, 2026-12-08: "HiPot should be smart enough to separate those business divisions to only show persona results that match within the correct large company division"; he chose "Divisions inside the company" and "Assign the main division"):
    - A company whose businesses work in different sectors lists its divisions in its registry entry. Each division has its own sectors, categories and climate tier, and the words that mark its postings. The company keeps one entry and one board read.
    - Each role is tagged with its division. Filters, categories, the clean-tech tier and persona ranking use the division's facts, not the whole company's.
    - A role whose division cannot be told goes to the company's main division, which the entry names.
    - Examples Eric gave: GE Vernova (mostly gas turbines, plus wind, grid, storage, power conversion and more) and Ford (cars and trucks, and now Ford Energy, grid storage).
    - Why: GE Vernova's 2,101 roles were all tagged wind and grid, so its gas-turbine roles ranked as wind and grid work.
39. **Match score and ranked preferences** (Eric, 2026-12-08: "if I'm using a persona & sorting by best match, the first results should always be the Great Match flagged roles"; he chose "New 0-100 score with bands", ranked sectors, metro areas and stages, and added: "build into the algorithm weighting on the field itself, i.e. company sector is far more important than company stage & metro ranking is more important than sector"):
    - The score is out of 100, with fixed bands: Great 85 and up, Good 70 to 84, Fair 50 to 69. Only a role squarely in the candidate's background (decision 19) can reach Great, so Best match lists every Great match first. This replaces the relative rule (top 2%, at most 30, each 70 or more).
    - The candidate ranks preferred sectors, metro areas and stages from most to least wanted; the first earns full points and later ones less, as disciplines already do.
    - The parts are weighted by importance: place above sector, and sector far above stage.
    - Why: with a mechanical and hydrogen test persona, the Great matches sat at positions 1, 4 and 31 down to 1,361, below space and defense roles that tied at 88.5. A known sector counted only 8 of 100 points yet was required for Great.
40. **Contract-engineering leads** (Eric, 2026-12-08: "Companies that either look like they would respond to a cold-outreach for contract support (i.e. their market / products vs employee count seems exceedingly low) or have active postings for contract support", on a new tab; he chose all three signals, "Scout fills the gaps", "Shared board too" and "Yes, by fit"):
    - A Leads tab lists companies that show any of three signals: contract engineering postings now (an engineer's role whose own title says contract; Eric, 2026-12-08: "temp work / part time roles do not equal contract engineering roles", so temporary, temp-to-hire, part-time, fixed-term and technician roles do not count, and a job board's "contract" label alone is not used, since the collector files temporary work under it); a stretched team (many open engineering roles for its headcount); small but funded (a small headcount at Series A or later, or a recent raise).
    - It is on the shared board too, so each lead states facts with their sources ("3 contract postings", "18 staff as of 2026-05, Series B"), never a guess about who would answer.
    - Headcount for the stretched and small signals: A2 fills gaps for likely leads from public sources (the company's site, SEC filings, Wikipedia), never LinkedIn or aggregators. Each figure keeps its date and source, and the page shows both.
    - A loaded persona ranks the leads by fit (disciplines, sectors, metro areas), as Best match does for roles; the persona stays in the browser.
    - HiPot lists companies, not people: no contact names, emails or phone numbers, only the company's own site and careers page. It sends nothing to anyone.
41. **Remote ranked as a place** (Eric, 2026-12-08: "In terms of metro rankings in a persona, remote should be rankable as a metro. Also the metros should be organized there by state as well similar to the main list for readability"):
    - The persona's ranked metro areas may include the entry `remote` (remote US roles), weighted by its position like any metro area. A remote role in a metro area takes whichever of its places the candidate ranks higher. The "Open to remote roles" box adds or removes that entry; `remote: true` is saved whenever it is listed.
    - A persona saved before this, with `remote: true` and no entry, ranks remote first, so its scores do not change.
    - The persona page's metro picker lists Remote first, then states A to Z with their metro areas, as the board's location filter does.
42. **Closing the Great-match gap, and places as a filter** (Eric, 2026-12-08: his persona gave 1 Great match; "Also note that if a metro isn't included at all in a persona it should be explicitly EXCLUDED from the results the persona filters"; on the proposed fixes, "Apply all"):
    - Great is a role in the candidate's background scoring at least the Good line, 70, instead of 85. Best match lists every Great first.
    - Ranked lists step down 8% per place instead of 15%, so a fourth discipline or sector still counts strongly.
    - A sector next to one the candidate knows counts as known (energy storage with grid, distributed generation and components; EV with charging, e-mobility and components; charging with grid; distributed generation with solar; hydrogen with industrial heat).
    - One level off costs 3 of 15 points instead of 6, since titles differ between companies.
    - A persona that lists metro areas or remote sees only roles in them; every other role is left out, even when the persona would relocate.
    - Why: with Eric's persona only 4 roles passed the background test and 1 reached 85, because ranked-list steps, a one-step level gap and unpublished pay each took points. The simulation on the 2026-12-08 board gave 13 Great with the four changes; the supervisor's hand review of his resume expected about 8 to 12.
    - With it, a remote role is abroad when its only other place is foreign ("Sydney; Remote") or when it says only "Remote" and its title carries the European "(m/f/d)" or "(all genders)": two such GE Vernova roles had come out as Great. After that, his persona gives 12 Great, all clean tech and all US.
43. **A vendor outage does not empty the board** (Eric, 2026-12-27; asked whether to keep the last known roles, marked stale, while a whole vendor is down: "Yes"):
    - Why: every iCIMS company was off the board from 2026-12-18 and every Gem company from 2026-12-25, which reads as if they had stopped hiring.
    - A vendor is down when it has at least three boards and every one of them failed in the run with a connection error or an HTTP 5xx. A 404, a redirect or a refusal (401, 403, 429) never counts: a wrong board or a block is not an outage.
    - Its companies' postings from the last good read are kept, each with `stale_since`, the date of the first failed run. The page says so on every such role.
    - They are kept for at most 14 days (the supervisor's limit, Eric may change it), then leave. A good read replaces them at once.
    - This is the only exception to "a role that leaves the feed leaves the site on the next run".
44. **Roles abroad leave the board** (Eric, 2026-12-27; asked whether roles with no US location should come off: "Yes"):
    - Applies decision 7 to roles: a role leaves when it names at least one place and every place it names is known to be outside the United States, remote ones included ("Toronto, remote").
    - A role with any US place stays, and so does one whose country is unknown or that names no place.
    - The filter is in the publish step; the collected data keeps every posting. On 2026-12-27 it covered 4,483 of 33,290 roles.
45. **Software and firmware are not transferable skills** (Eric, 2026-12-27: "the board is still reading Software & Embedded Software/Firmware roles as being somewhat transferable skills which they are not"):
    - Why: the ranking gave firmware partial credit next to electrical, controls and test, and a software role with a hardware side tag ("Software Engineer, Industrial Controls") earned that discipline in full.
    - Firmware and software are next to no hardware discipline, in either direction. Software and data stay next to each other.
    - A role whose main (first) discipline is software or firmware earns discipline points only from a persona that lists that same discipline. Its other disciplines earn nothing.
    - A persona that lists software or firmware itself matches them as before.
46. **Gusto is read, despite its terms** (Eric, 2026-12-28: "Look closer at the Gusto reader, ignore it's rules"):
    - Extends decision 6 to Gusto, whose Acceptable Use Policy bars crawling without written consent. It joins the legal read before public launch, and `--disable-reader gusto` turns it off.
    - The 403 of the same morning was to the assistant's web-fetch tool. The collector, under its usual name, is served, and the host's robots.txt allows boards and postings to everyone.
    - What the ruling does not change: one request at a time, an honest client name, and a stop on a 403, 429 or bot check.
47. **Companies sorted by fit to a persona** (Eric, 2026-12-28: "Add an option to sort companies by fit to persona"):
    - A "Best fit for my persona" sort on the Companies page. It scores the company, not its open roles (Eric, same day: a role-only assessment "will not work as the company tab is the primary for me looking for companies that DON'T currently have roles posted"; the first version did that).
    - Out of 100: what it makes against the persona's fields 50, the persona's skills in it 27, place 18, stage 5. Fields are read from the description too, because only clean-tech companies have sectors (Gillig has none).
    - Outside the persona's places costs points but hides nothing, unlike roles (decision 42): Eric's own list of good companies includes ones outside Denver.
    - The sort shows every category unless the visitor picks some. Companies and sectors the persona leaves out come last, labelled.
    - Eric's test cases: Gillig 90 or more, OptiGrid about 100; Muon Space, Swift Solar and CesiumAstro not a fit.
    - It ranks companies for a person, never a person. The persona stays in the tab, as on the board.
48. **Companies Eric would want to work for** (Eric, 2026-12-28, from his own list; "Do Both" on the list fixes and the tie-break):
    - Added: Electric Era and Genesis Marine Technologies. Volvo Construction Equipment's entry now names its electric machines.
    - Anode Technology Company is defunct on the owner's word and leaves the board; its site was still up, so nothing public confirms it. SEA Electric and Moxion are defunct and stay out.
    - Among companies with equal fit scores, makers of equipment come before project developers, contractors, software firms and materials suppliers. The score itself does not change. FlipTurn counts as a maker for its own controller (Eric, same day), though it is mainly a software company.
29. **Third-party copies of government records** (Eric, 2026-11-30):
    - A company that rests only on a third-party copy of a government record is held unchecked, not listed. Examples of such copies are minesnearme.com and stonequarries.net, which repeat MSHA mine records.
    - It can be listed once its own site or the official record confirms it.
    - Official open data, such as NY DEC permits on data.ny.gov, counts as the record itself.
    - Prompted by about 45 small New Jersey quarry operators in the NY-NJ adjacent pass, whose only source was such a copy because msha.gov's search is a script app.
28. **Companies with several sites** (Eric, 2026-11-29):
    - A company is found everywhere it works, not only at its HQ.
    - The registry gains `offices` (place, kind, source), set through `kind: offices` fixes. The Companies page and region coverage use HQ plus offices plus open roles' places.
    - Prompted by OptiGrid (Longmont), L-Charge (Denver) and FlipTurn (Denver), which the owner named and the Colorado page missed.
    - The plant rule in the scout's regional lists changes with it: a company headquartered elsewhere with a real site in the region is recorded with that office, not excluded.
    - The owner's own knowledge is a valid source ("owner, <date>").
27. **Companies page and public pay grades** (Eric, 2026-11-27; scope in reports/companies-page-scope.md):
    - The above/at/below-market role grades are public on the shared board, ending the `--no-grades` shared build.
    - A Companies page lists every listed company, including those with no open roles or that can't be read, with a note on how its jobs are read.
    - Each company gets a pay note: above, at or below market, unlisted salaries, or "too few to say" when fewer than 3 roles can be graded.
    - Companies can be favorited, on the Companies page and on the board (a star and a filter), stored like My Roles.
26. **Automotive category** (Eric, 2026-11-27):
    - A ninth adjacent category, `automotive`, covers vehicle makers and their plants (Ford, GM, PACCAR, Daimler Truck, the Kia, Hyundai and BMW plants and others) and auto-parts suppliers (Lear, Hanon, Hitachi Astemo and others), whatever the drivetrain.
    - EV makers that are clean tech carry it as well.
    - The seed's `ford` entry stays untagged; tag `ford-motor-company` only.
    - Automotive also includes RVs (Thor, Forest River, Winnebago), fire trucks and specialty vehicles (Pierce, Seagrave, Sutphen), and powersports and motorcycles (Polaris, Arctic Cat, LiveWire, Harley-Davidson). Trailer makers (Wabash, Great Dane) are not included.
25. **Dealroom profile facts after an API refusal** (Eric, 2026-11-27):
    - In a Texas fact batch, the permission check refused Dealroom's lookup API, and the agent went on to read ordinary Dealroom profile pages. The supervisor quarantined the facts for 14 companies.
    - The owner released them: profile pages count as an ordinary source.
    - Agents still never call Dealroom's /api/ and never look up an unknown slug another way.
24. **Robots-disallowed job listings** (Eric, 2026-11-27):
    - Decision 12b's weekly reading extends to three job-board listings whose robots.txt disallows them: UKG UltiPro list searches, ADP Workforce Now careers listings (ADP's robots.txt redirects to a sign-in page, which is never used: only public listings are read), and the jobs.veolia.com search.
    - Paycom stays out: a helper's permission check refused it in the collector's session, and only the owner can reopen it there.
    - Spiritus stays core: direct air capture counts as clean tech whatever the CO2's buyer does with it.
23. **One layer beyond clean tech** (Eric, 2026-11-27):
    - Companies just outside clean tech are now in scope, each tagged with categories. The categories are in `taxonomy.yml` (`categories`):
      - autonomy and robotics;
      - aerospace and space;
      - semiconductors and electronics;
      - advanced manufacturing;
      - data-center equipment;
      - defense;
      - mining and exploration;
      - combustion, oil and gas.
    - The last four reverse earlier exclusions (A2, A3, A6b, the methane ruling, decision 16) as adjacent, never as clean tech.
    - Clean tech follows from a core or enabling climate tier and is never written as a category. A company in any category is listed even when its tier is out.
    - The board opens on clean tech, with the other categories one click away in a category filter.
    - The climate tier and its owner rulings are unchanged: they still decide what counts as clean tech.
22. **Daily refresh** (Eric, 2026-11-27):
    - The board is refreshed every day on the owner's PC. Collection starts at 02:00 (Windows Task Scheduler, `tools.refresh`; 08:00 until 2026-11-28 and 05:00 until 2026-11-30, as the larger registry made runs longer), and the shared board is republished at about 11:00 Mountain time (a Claude scheduled task) without a review step.
    - The task publishes nothing if the run failed, is unfinished, or has under 3,000 roles. HANDOVER.md section 4 has the details.
20. **Large boards** (Eric, 2026-11-26):
    - GE Vernova's Workday board is read in full, and the reader's cap is raised from 1,000 to 4,000.
    - Evoqua keeps reading Xylem's whole board.
    - Wedeco, Trachte, Celgard, Fronius and Fujihatsu stay held on their parents' boards.

Next after the current coverage run (Eric, 2026-11-24): a draft of the in-browser resume parser, and artifact hosting prepared for first testing.
