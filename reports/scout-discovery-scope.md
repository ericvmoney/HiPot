# How the scout finds small companies, and how to add to it

Supervisor, 2026-11-30, at the owner's request. Eric suggested two additions: a search engine with less SEO and ad bias (DuckDuckGo), and tracing young companies through VC and accelerator portfolios (Eclipse, Y Combinator and others). The answers he needs to give are in section 5.

## 1. How the scout finds companies today

For each region, A2 builds a reference list in `data/screening/universe/<region>.yml`, in three steps:

1. **Harvest.** Read named lists (sources) and record every company they name.
2. **Identity pass.** Match each company against the registry and check that it exists, from its own site or a primary record.
3. **Judging.** Judge each new company against the rubric. The new ones become proposals.

Web search fills in facts during steps 2 and 3. Discovery itself comes from the named lists. Across the 20 reference lists (3,803 companies named):

| Kind of source | Sources | Companies named only by this kind | Of those, now in the registry |
|---|---|---|---|
| Investors and accelerators (portfolios, cohorts, fellows) | 408 | 1,296 | 942 |
| Government grants and awards (DOE, ARPA-E, state energy offices) | 176 | 688 | 524 |
| Industry associations and member lists | 55 | 324 | 245 |
| News and list articles | 87 | 217 | 166 |
| Trade shows | 3 | 70 | 40 |
| Other | 96 | 521 | 437 |

The kinds were sorted by keywords in each source's name, so the counts are approximate. The conclusion is not: **portfolios are already the scout's largest discovery source.** A third of all companies came from a portfolio and nowhere else. Y Combinator is read through a public mirror of its directory, and Eclipse through its company pages.

## 2. Where the portfolio idea still adds a lot

The coverage is lopsided:

- **The clean-tech lists read the climate investors almost everywhere:** Lowercarbon, Breakthrough Energy Ventures, Energy Impact Partners, Prelude, Congruent, Activate, Greentown Labs and Third Derivative.
- **The adjacent lists read almost no investors besides Y Combinator.** These cover robotics, aerospace, semiconductors, defense and advanced manufacturing. In the Colorado, Mountain West, Texas, Southeast and remote adjacent lists, not even Y Combinator was read.
- **Eclipse, Construct, Piva, Obvious and Root were read only for the Bay Area clean-tech list.** Their portfolios span the country.
- **Lux, Founders Fund, 8VC, Countdown Capital and SOSV/HAX were never read.** a16z was read only for the Bay Area adjacent list (American Dynamism is its hardware and defense practice). These are the main early backers of US hard tech: robotics, space, defense and manufacturing.
- **The adjacent proposals skew to established firms.** Midwest adjacent has 125 startups and 154 established companies. Mountain West adjacent has 106 and 78. Most small adjacent companies are probably still unfound.

A portfolio is national. Reading it again in every regional pass costs more and misses companies in regions without a pass. A better design:

- **One national portfolio pass.** Read each investor's or accelerator's list once into `data/screening/portfolios/<fund>.yml`: company, website, fund, date seen. Match the whole index against the registry. Unknown companies go through the usual identity pass and are routed to regions by their HQ and offices.
- **Re-read monthly.** A company added to a portfolio since the last read is a new, small, funded company: exactly what the board wants. The comparison with the last read finds them.
- **Robots.txt checked today (2026-11-30):**
  - Eclipse, Lux, Founders Fund, a16z, 8VC, Countdown, SOSV, Root, Construct and AFWERX allow agents.
  - Shield Capital's robots.txt bars anthropic-ai and ClaudeBot, so it is out (decision 17).
  - Techstars refused us on 2026-11-26 and stays out.
- **Investor job boards** (jobs.<fund>.com, built on Getro or Consider) list each portfolio company with a link to its own careers page. They are useful for discovery and for finding a company's job board. Roles still come only from the company's own posting, so this keeps the data-honesty rule. Check each one's robots.txt before reading it.

Accelerators and lab programs to add:
- HAX (through SOSV);
- Starburst (aerospace);
- AFWERX and SpaceWERX (Air Force and Space Force SBIR awards, official);
- the lab-embedded fellowships not yet read in every region: Innovation Crossroads (ORNL), West Gate (NREL), Chain Reaction Innovations (Argonne) and Breakthrough Energy Fellows;
- NSF's SBIR portfolio (seedfund.nsf.gov, whose robots.txt bars only /data).

## 3. The search-engine idea

**DuckDuckGo does not work for this:**
- **robots.txt:** it disallows `/html` and `/lite` for every agent, and those are its only pages a script can read. Decision 17 makes discovery sources follow robots.txt.
- **Terms of use:** they forbid automated queries.
- **Its index:** most of its web results come from Bing. It removes ads and tracking but keeps search-engine ranking, so the SEO bias Eric wants to avoid remains.

**Engines with their own index and an official API** exist: Brave Search (with a free tier) and Mojeek (paid). Each needs an account and an API key, which only Eric can create. They would help with keyword discovery, such as "solid-state transformer startup Ohio". They would still rank by popularity, though less shaped by ads.

**A better fix for the bias: discover from records, not rankings.** A small hardware company with no marketing budget ranks poorly in any engine. It still leaves official traces:

| Record | What it gives | Access, checked 2026-11-30 |
|---|---|---|
| **SBIR/STTR awards** (small firms only, by law under 500 people) | Company, city and state, topic, agency, year. Hardware-heavy at DOE, DoD, NASA and NSF. | sbir.gov refuses scripted requests and is on the blocked list. The same awards are published on USAspending.gov, the Treasury's official open-data API, meant for programs, with no key. Whether to use it is Eric's call (section 5). |
| **SEC Form D** (filed by nearly every startup that raises money) | Company, address, industry group, date and amount raised. A near-complete list of young funded companies by state. | sec.gov answered 403 to our generic client name. SEC's access policy asks automated clients to state a contact email, so this needs Eric's decision. Its industry groups are coarse, so the list is large and noisy. |
| **Patents in the climate class** (CPC Y02 and Y04) by small assignees | Stealth-stage hardware companies, before they hire in public | PatentsView's API needs a free key, which means an account. Its search host did not answer today. |
| **State permit and award data** (already used: NY DEC, Colorado OEDIT, state energy offices) | Plants, mines, grants | Keep. Decision 29 holds: official records only, not third-party copies. |

## 4. Recommended order

1. **National portfolio pass** (no new access needed), after A2 finishes the Southeast adjacent list:
   - About 15 hard-tech and adjacent investors: Eclipse, Lux, Founders Fund, a16z American Dynamism, 8VC, Countdown, SOSV/HAX, Root, Construct, Piva, Obvious and DCVC nationally.
   - The accelerators in section 2.
   - The climate funds already read per region, read once nationally to catch companies outside the 11 regions.
   - Expect a few hundred new candidates. Small companies are the point.
2. **Monthly re-read** of that index, reporting only new portfolio entries.
3. **SBIR awards through USAspending.gov**, if Eric approves (section 5): filtered to hardware topics and the agencies that fund hardware, then routed by state.
4. **SEC Form D, patents and a search API** only if Eric wants them. Each needs his decision on a contact email, an account or a download.

Cost: A2 has hit its usage limit twice in two days. Step 1 is a few days of A2's time. It is cheaper than another regional pass, since each list is read once.

## 5. Owner decisions

**Answered 2026-11-30** (PLAN.md decisions 30 to 32):
1. Portfolio pass: yes, after the Southeast adjacent list, with a monthly re-read.
2. SBIR from USAspending.gov: yes.
3. SEC Form D: Eric will give a contact address. Not started until then.
4. Search API: not asked yet. It comes after steps 1 to 3.

The questions as put:

1. **Run the national portfolio pass** (step 1), with a monthly re-read? Recommended.
2. **SBIR awards from USAspending.gov.** sbir.gov blocks scripts, and our rule is to stop on a block. USAspending is a separate official government system built for programmatic use, publishing the same awards. Using it is not a workaround of a permission refusal, but it reaches data a site has refused us. Recommended yes, but only Eric can rule.
3. **SEC Form D:** give SEC a contact email for its client rule, or skip it. Recommended: skip for now.
4. **A search API** (Brave or Mojeek, which need his account and key): only if keyword search still misses companies after steps 1 to 3. DuckDuckGo is out (section 3).
