# Plan: Session Hours by Center

## 1. Goal

Every Monday the director needs to know which centers and clients fell short on session hours last week, without spending the morning in a spreadsheet, and with numbers they trust enough to act on.

We build two things:
- **The core report:** clean the data, calculate the hours, flag who is behind.
- **The AI workflow deep dive:** a short weekly note that Claude drafts and that never states a wrong number.

## 2. Success criteria

| # | Success criterion | How we know it's met | Delivered by |
|---|---|---|---|
| S1 | The director can **see** authorized, scheduled and delivered hours side by side for every center in every week. | The report lists every center for all 6 weeks, each with all three figures. Any blank says why it's blank. | §5, §7 |
| S2 | The director can **trust** each hour figure, and can **see** what was set aside or corrected to get it. | Hand-worked answers on a small made-up dataset match exactly. One real center-week is traced by hand from the raw rows to the report. The report shows rows read = rows used + rows set aside, with a count for each reason. | §3, §4, §5, §7, §11 |
| S3 | The director can **act on** a list of the centers and clients falling behind last week, and can **see** why each one is on it. | The rule is stated in one plain sentence next to the list. Each flag shows the numbers behind it, so the director could recompute it. Hand-worked tests sit just above, exactly at and just below the line. | §6, §7 |
| S4 | The director can **read** a short weekly note that says where to look first, and can **trust** every number and every "behind" claim in it. | (1) Tests feed fake replies containing an invented number, a true number attached to the wrong center, and a false "behind" claim. None of them reaches the director. (2) When anyone is behind, the note must name the top-ranked center first (outside the overall summary), or the top-ranked client when no center is behind (§6). A fake reply that leads with anyone else, or names no one, is rejected. (3) The real note at the end is checked against the report by hand. | §8 |
| S5 | The director can **trust** that a note which fails its checks never reaches them looking like a good one, and that the report still arrives. | Tests with a malformed reply, an API error and a refusal: the director still gets the report, is told the note wasn't verified, and never sees the unchecked draft. | §7, §8 |
| S6 | The director can **get** the report and note from a new export in one step, instead of a morning of copying and fixing numbers in a spreadsheet. | One documented command turns the export files into the report and the note. We run it on the real data at the end and show the output. | §9 |
| S7 | The director can **filter** the report to one region. | Picking a region shows only that region's centers and clients in the lists of who's behind and in all centers, with every number unchanged. Tests check that each of those rows carries its home center's region. The filter is checked by hand in the browser on the real data. | §3, §5, §7 |

## 3. Data rules

**Principles**
- The files in `data/` are read as text and never edited.
- **A missing file or column stops the run** with an error.
- **A bad row in `centers`, `clients`, `therapists` or `authorizations` also stops the run.** These files are master data, so dropping one of their rows would silently drop a client or an authorization. A bad row has a blank field, a duplicate ID, an ID that points to nothing, or a date or number that won't parse.
- **Each region is spelled one way.** A center's region is trimmed, its inner spaces are collapsed, and it's title-cased, so `NORTH `, ` north` and `North` are one region. A blank region stops the run, like any blank master-data field.
- Each rule that handles a session row does exactly one thing:
  - **Fix:** correct the value and count the fix.
  - **Set aside:** keep the row out of every hour figure and record the reason.
  - **Flag:** keep the row and show the issue to the director.
- **Never guess silently.** A session value that no rule can read is set aside with a reason. That covers an unknown status, an unreadable timestamp, and a duration that's non-numeric or implausible.

**Rules**

| # | Problem in this export | Rule | Type |
|---|---|---|---|
| P1 | Status is spelled 10 ways for 4 statuses. For example, completed appears as `completed` 1308, `Completed` 636, `COMPLETE` 607. Matching only `completed` finds about half the completed rows. | Lowercase the value and drop `-`, `_` and spaces, then map: `completed`/`complete` → completed, `cancelled`/`canceled` → cancelled, `noshow` → no_show, `scheduled` → scheduled. Anything else is set aside as "unknown status". | Fix |
| P2 | Duration is in seconds for 318 rows (3600–10800), all at Harbor, and in minutes everywhere else (60–180). Summed as minutes, Harbor would show 40,074 h instead of about 1,276 h. | A value from 15 to 480 is minutes. Otherwise, if dividing by 60 gives a whole number from 15 to 480, it's seconds and gets converted. Anything else is set aside as "implausible duration". | Fix |
| P3 | 142 session IDs appear twice. 82 are exact copies (e.g. `S100591`), and 60 are an old `scheduled` row followed by a newer final row (e.g. `S100400`). | The row with the newest `last_updated` wins. Older rows are set aside as "exact copy" or "older record". If two rows have the same ID and the same `last_updated` but different content, both are set aside as "conflicting records" (there are none today). | Set aside |
| P4 | 18 sessions (43.0 h), all in the week of 11-09, are still `scheduled` after their start time (e.g. `S101505`). | A `scheduled` session that starts before the export time becomes **not_recorded**. It counts as scheduled but not delivered, and is shown on its own. A `scheduled` session that starts after the export time is **upcoming** and counts only as scheduled (there are none today). | Flag |
| P5 | Three clients have authorizations but no sessions at all: CL0040, CL0043 and CL0058, together 70 h/week. Anything built from session rows drops them. | `client_weeks` is built from authorizations, so every authorized client gets a row every week, whether or not they had sessions. | Shape |
| P6 | Five sessions belong to clients who aren't in `clients.csv` (CL9001–CL9005, e.g. `S102901`). | Set aside as "client not on roster". A session that falls in a week with no active authorization for its client is set aside as "no authorization that week" (there are none today). | Set aside |
| P7 | 14 sessions have a blank `center_id` (e.g. `S102303`). Where `center_id` is filled, it always matches the client's home center. It differs from the therapist's home center 244 times. | A session always belongs to its **client's home center**. A `center_id` that is blank or that disagrees with the home center gets counted (14 blank and 0 disagreeing today). | Fix |
| P8 | Seven authorizations change partway through a week: the old one ends Tue 10-27 and the new one starts Wed 10-28. | **Prorate by day:** each day gets 1/7 of whichever weekly rate is active that day. For CL0023 in the week of 10-26: 20×2/7 + 30×5/7 = 190/7 ≈ 27.1 h. | Calc |
| P9 | The same client is booked at overlapping times in 401 pairs of sessions, 159 of them at the same start time. | **Count the client's time once:** take the union of the time intervals within each client-week. For scheduled hours this covers all sessions; for delivered hours, completed sessions only. The data-quality section shows the overlap count and the hours removed. | Calc + Flag |

**Checked and clean in this export:** the four master files have no blanks and no duplicate IDs, and every ID they reference exists. Authorizations have no gaps or overlaps. Every timestamp parses. Every session falls inside the window, and none is on a Sunday. There are no unknown therapists. Regions are spelled one way: East (Eastgate, Lakeview), North (Northside, Valley) and South (Harbor).

## 4. Clean data shape

After cleaning, the code never reads the raw CSVs again. Everything downstream uses these four tables.

| Table | One row per | Columns | Promises |
|---|---|---|---|
| `sessions` | Session that was used | `session_id`, `client_id`, `center_id`, `week`, `start`, `end`, `minutes`, `status` | Each ID appears once. Status is one of: completed, cancelled, no_show, not_recorded, upcoming. Minutes are 15–480. The client and center are known. `center_id` is the client's home center. |
| `ledger` | Raw row that was set aside, or used session that was fixed or flagged | `raw_row`, `session_id`, `kind` (set aside / fixed / flagged), `reason` | rows read = rows used + rows set aside |
| `client_weeks` | Client per week with an active authorization (60 × 6 = 360 here) | `client_id`, `center_id`, `week`, `authorized_h`, `scheduled_h`, `delivered_h`, `not_recorded_h`, `short_h`, `delivered_pct`, `not_booked_h`, `booked_not_delivered_h`, `over_booked_h`, `behind`, `may_clear`, `weeks_behind`, `rank` | Built from authorizations, not sessions |
| `center_weeks` | Center per week (5 × 6 = 30) | The same hour columns, summed, plus `clients_behind`, `behind`, `weeks_behind`, `rank` | Each figure equals the sum of the center's clients |

## 5. Definitions

- **Week:** Monday to Sunday, named by its Monday. A session belongs to the week its start falls in. The report covers every week from the first session's week to the last (6 weeks here).
- **Export time:** the latest `last_updated` in `sessions.csv`.
- **Center:** the client's home center.
- **Region:** the region of the client's home center, from `centers.csv`.
- **Authorized hours:** prorated by day (P8). A center's figure is the sum of its clients'.
- **Scheduled hours:** the client's booked time across every status, with overlapping time counted once.
- **Delivered hours:** the client's time in completed sessions, with overlapping time counted once.
- **Not-recorded hours:** time in not_recorded sessions. This is part of scheduled hours.
- **Hours short** = authorized − delivered, with a floor of 0.
- **Delivered %** = delivered ÷ authorized.
- **Gap split.** It splits the hours short, so the two parts always add up to the hours short:
  - Not booked = authorized − scheduled, with a floor of 0.
  - Booked but not delivered = hours short − not booked.
- **Booked over authorized** = scheduled − authorized, when that's above 0. It's a flag, not an error: the row is kept, and the director is shown it.
- **Precision:** calculations keep hours exact, as fractions, so a value sitting exactly on the 80% line is never misjudged. Values are rounded only for display: hours to 1 decimal, and percentages rounded **down** to a whole number, so a row that's behind can never show "80%".

## 6. Falling behind and ranking

- **Behind = delivered hours below 80% of authorized hours for the week.** Exactly 80% is not behind.
  - The same rule applies to clients and to centers, using the center's totals.
  - The report prints the rule in one sentence.
- **Why authorized hours:** that's the care clients are approved to get.
- **Why a percentage:** it judges 10 h and 35 h clients fairly.
- **Why 80%:** on the real data, 90% flags every center every week, and 70% accepts 30% of care going missing.
- **Shown with each flag:**
  - weeks behind (out of the weeks in the report), in a week-by-week table that gives the delivered % of each week,
  - the gap split,
  - not-recorded hours,
  - **may clear** when the client's time in completed and not-recorded sessions, with overlapping time counted once, reaches 80%,
  - a **booked over authorized** marker, when scheduled hours exceed authorized hours.
- **Ranking (where to look first):** only centers and clients that are behind are ranked. Most hours short first. Ties go to the lower delivered %, then to the ID. Centers and clients are ranked separately.

## 7. Report (core)

`out/report.html` is a single file with light styling: a boxed note, clean tables, and highlighted rows for anyone behind, all from one CSS block.

It's built only from `client_weeks`, `center_weeks` and `ledger`, and it's complete without the note. Under its title, it says which weeks the export covers. Each table covers one time frame, named in its heading.

Sections, in order:
1. **Note slot.** One of:
   - the checked note, labelled "AI draft · N numbers checked ✓",
   - a banner reading "AI note failed checks: <reason>",
   - a banner reading "AI note not run: no Claude credentials".
2. **Region filter**, right under the note, in a bar labelled "Filter by region" that stays at the top of the screen while scrolling and says what it narrows: "All regions", then each region A–Z. Picking a region hides the other regions' rows in sections 4–6 and changes no number. A table left with no rows says "None in this region." The note, the rule and data quality always cover all regions. Without JavaScript, every row shows.
3. **The falling-behind rule**, in one sentence.
4. **Centers behind last week, ranked.** That week only: authorized, scheduled, delivered, delivered %, hours short, not booked, booked but not delivered and not recorded, and a "booked over authorized" marker.
5. **Clients behind last week, ranked.** The same columns, plus "may clear", "no sessions" and "booked over authorized" markers. Below them, the same clients week by week: each week's delivered %, shaded when behind, and weeks behind.
6. **All centers × all weeks.** Each center week by week: each week's delivered %, shaded when behind, and weeks behind. Then each center-week's authorized, scheduled and delivered hours.
7. **Data quality**, as the director reads it: what's wrong in the export, and whether it changes the numbers.
   - Rows read, sessions counted, and the rows not counted: repeats of a counted session, and rows that can't be counted.
   - Not counted, so missing from every hour figure: each problem and how many.
   - Counted, but worth a look: not recorded (with how many clients may clear), overlaps (with the hours counted once), and client-weeks booked over authorized (listed).
   - Corrected, with no effect on the numbers: repeats, status spellings, durations in seconds, and blank or differing centers.
   - The rows not counted, listed in a collapsed section.

## 8. Weekly note (deep dive)

**Content**
- The note covers the last week.
- 1–6 bullets, 150 words or fewer.
- It covers:
  - the headline (centers and clients behind, and who's on track),
  - the top centers and why (the gap split),
  - the top clients,
  - unconfirmed sessions.
- It gives no advice and no change since last week.

**Who writes what**
- **Code** computes every fact and writes it onto cards as exact phrases, each pairing a number with its label.
- **Claude** chooses which card phrases to use, their order after the first, how they're grouped, and the connecting words, in its own words.
- Claude sees only the cards and the rules, never the raw rows.

**Cards**

Phrases are filled in by code. `{n}` is the number of weeks in the report.
- **One card per center that's behind:**
  - `{pct}% delivered`
  - `{h} h short`
  - `{w} of {n} weeks behind`
  - `{h} h not booked`
  - `{h} h booked but not delivered`
  - a share phrase for the larger part of the hours short, such as `about half of the gap not booked` or `most of the gap booked but not delivered`, using the bands about half (50% to under 60%), most (60% to under 90%), almost all (90% to under 100%) and all (100%). When the two parts are equal, it describes not booked.
  - `{n} clients behind`
  - `{h} h with no recorded outcome`, if there are any
- **One card for each of the top 10 clients that are behind:**
  - `{pct}% delivered`
  - `{h} h short`
  - `no sessions in {n} weeks` or `no sessions this week`, when true
  - `may clear once outcomes are recorded`, when true
- **One overall card:**
  - `week of 9 Nov 2026`
  - `{x} of {y} centers behind`
  - `{x} of {y} clients behind`
  - `only {names} on track`
  - `{n} sessions ({h} h) with no recorded outcome`
  - `{k} flagged clients may clear`
- **Names:** centers by name; clients as `CL0043 (Valley)`. Claude must write a name exactly as it appears on the card. The center in brackets is part of the client's name for every check.

**Claude's reply:** JSON shaped as `{"bullets": [string, …]}`, with 1–6 bullets.

**Checks.** Code runs them on every reply, sentence by sentence:

| # | Check | Rejects, for example |
|---|---|---|
| 0 | **Shape.** The reply is valid JSON that matches the schema. | Malformed text |
| a | **Leftover numbers.** The checker ticks off every card phrase and every card name in the sentence; it never changes the reply. No number may be left unticked: a digit, a number written any other way (VI, ½) or a sign added to a card number (–18.0). Nor may a number word (one, two, half, third, hundreds, twice, …), share word (most, majority, almost all, …), quantifier (all, every, only, none, both, …) or negation (not, no, never, n't, …). These words can state a count or flip a claim, so they're allowed only inside a card phrase, such as "only Northside on track" or "no recorded outcome". They're short, closed lists, so every one can be listed. A client written any other way than its card name (a bare `CL0043`, the wrong center, a made-up ID) keeps its digits and fails. Names and phrases come from each run's cards, so new centers and clients need no change. | "Lakeview: 120 h short." · "Valley: 20.0 h not booked" (Valley's 20.0 h is booked but not delivered) · "Lakeview is hundreds of hours short." · "Birch is not behind." · "Only Lakeview is behind." |
| b | **Ownership.** Every center or client named in a sentence owns every card phrase in that sentence. A sentence with a center or client phrase must name at least one of them. Overall phrases need no name. | "Valley: 121.0 h short." (that's Lakeview's figure) · "Its gap: 62.5 h not booked." (no name) |
| c | **Names.** Every center or client named has a card, which means it's behind. Names count in any capitals. A center that's on track may appear only inside the overall "on track" phrase. | "Northside: 50% delivered." · "NORTHSIDE is behind." |
| d | **Priority.** When anyone is behind, the note must name the top-ranked center, or the top-ranked client when no center is behind, and that must be the first name in the note. Names that appear inside overall phrases (such as "only Northside on track") don't count, and a client's center in brackets, such as the "(Valley)" in `CL0043 (Valley)`, belongs to the client mention. | A note that opens with Harbor · a note that names no one |
| f | **Length.** 150 words or fewer. | |

**Failure handling**
- If any check fails, Claude gets one retry, with its draft and the list of failed checks.
- If the retry fails too, the director sees the banner and no note.
- A refusal or an API error gets no retry, and the director sees the banner. The server-side fallback has already re-run a refused request on another model.
- An unchecked draft is never shown.
- With no credentials, the banner reads "AI note not run".
- **Every note run is recorded** in `out/note_log.json`: the cards sent, each reply as received, each check's result, and the outcome. It's for us, so we can learn from failures (or build an eval later). It isn't linked from the report.

**The Claude call**
- Model `claude-opus-5-5`.
- Structured JSON output, using the schema above.
- Effort set explicitly to `medium`.
- Server-side refusal fallback turned on, with default routing.
- The call is passed in as a function, so tests can use a fake.

**Guarantee and limit**
- **Guarantee:** a number, share, count or negation reaches the director only inside a phrase our code wrote on the card of the center or client named next to it, and only centers and clients that are behind are named.
- **Limit:** Claude's other words are its own and aren't checked: no list could hold every cause, trend or judgement. So a made-up cause or judgement with no number in it, such as "a scheduling problem", would be shown; the rules tell Claude not to write one. The note may leave out someone who is behind; the report lists everyone.

## 9. Architecture

**Stack:** Python 3.10. All logic uses the standard library. The only dependencies are `anthropic` (for the note) and `pytest` (for tests). There's no pandas, no server and no database, and every run starts from scratch. The page carries one small script, which only hides rows for the region filter; every number comes from Python.

```
session-hours-report/
  data/                  raw CSVs, never edited
  session_report/
    __main__.py          python -m session_report --data data --out out
    load.py              read the 5 CSVs as text; stop on a missing file or column, or a bad master-data row
    clean.py             §3 rules → sessions + ledger
    tables.py            client_weeks, center_weeks: proration, overlaps counted once, flags, ranking
    cards.py             §8 cards for the last week
    note.py              ask Claude → checks 0–f → retry once → note or banner; write out/note_log.json
    report.py            out/report.html, with the region filter
  tests/                 one test file per module; Claude is faked
  out/                   generated, ignored by git
  planning/              PLAN.md, WALKTHROUGH.md, implementation_plan.md
  README.md  requirements.txt
```

```
CORE       load ─► clean ─┬─► sessions ─► client_weeks, center_weeks ─┐
                          └─► ledger ──────────────────────────────────┴─► report.html
                                                                              ▲
DEEP DIVE  client_weeks, center_weeks ─► cards ─► Claude ─► checks ─► note ──┘ (slot at top)
```

**Credentials** for the one real call: run `ant auth login`, or set `ANTHROPIC_API_KEY`. Done in Stage 6.

## 10. How we build

- **Test-first, one file at a time:** write all the tests for the file's commit (implementation_plan.md §4), run them and see them fail, write the real logic, then clean up. This applies to:
  - `clean.py` (every §3 rule),
  - `tables.py` (proration, overlaps counted once, every hour definition, the 80% flag, may clear, weeks behind, ranking),
  - `cards.py`,
  - `note.py` (checks 0–f, retry, banners),
  - the master-data check in `load.py` (a bad row stops the run).
- **Smoke test only:** reading the CSVs in `load.py`, `report.py`, `__main__.py`, and writing `out/note_log.json`.
- Expected values are worked out by hand on small made-up data, never copied from what the code prints.
- Never edit a test to make it pass. If a test looks wrong, stop and raise it.
- Claude is faked in tests, covering a good reply, wrong replies, a malformed reply, a refusal and an API error. One real call happens at the end.
- There's a git commit after each file, once its tests pass (9 commits; `note.py` takes two).
- Never edit `data/`.
- **Final run on the real data:**
  - compare the results with §11,
  - trace one center-week by hand from the raw rows,
  - check the real note against the report by hand.
- **README (one page):**
  - how to run it,
  - the falling-behind definition and why,
  - the data problems and how each is handled (§3),
  - how the numbers were checked,
  - what's not done and what comes next (§12),
  - the interpretations (§13),
  - the AI mistakes (§14),
  - time spent (tracked by the user).

## 11. Real-data reference numbers

These come from throwaway scripts written during planning, independently of the build. If the real run disagrees, one of the two is wrong: investigate rather than overwrite.

- **Rows:** 3,047 read; 147 set aside (82 exact copies, 60 older records, 5 clients not on roster); 2,900 used.
- **Fixes on used sessions:**
  - 311 durations converted from seconds (318 raw rows, minus the copies and the CL9002 session that's set aside),
  - 14 blank centers,
  - 0 centers that disagree.
- **Flags:** 18 sessions not recorded (43.0 h), all in the week of 11-09.
- **Delivered, all weeks:** about 5,282 h. It would be 5,704 h if overlapping time were counted twice.
- **Week of 11-09 (authorized / scheduled / delivered):**

  | Center | Authorized | Scheduled | Delivered |
  |---|---|---|---|
  | Lakeview | 240.0 | 177.5 | 119.0 |
  | Valley | 260.0 | 189.0 | 169.0 |
  | Eastgate | 280.0 | 231.5 | 193.5 |
  | Harbor | 250.0 | 206.0 | 191.0 |
  | Northside | 225.0 | 210.5 | 196.0 |

  - 4 of 5 centers are behind (all but Northside).
  - 37 of 60 clients are behind, and 6 of those may clear.
  - Booked over authorized: 0 client-weeks (all weeks).
  - Top clients by hours short: CL0043 30.0, CL0058 30.0, CL0019 16.0, CL0059 13.5, CL0023 13.0.
- **Proration:** CL0023 in the week of 10-26 is authorized for 190/7 ≈ 27.1 h.

## 12. Out of scope and known limits

- **Pipeline work:** merging several exports, keeping history, scheduling runs.
- **Interface:** anything beyond light styling and the region filter.
- **Note:** no advice, and no change since last week. It always covers all regions, so with a region picked it can name centers and clients the page hides.
- **Not in this data, so not handled:**
  - overlapping authorizations for one client (authorized hours would double),
  - a client moving centers (`clients.csv` has no history),
  - the insurer's own week definition (we prorate by day instead),
  - one region spelled with different words, such as `Northeast` and `North East` (they stay two regions).
- **Note wording:** outside card phrases, only numbers, shares, quantifiers, negations and names are checked. A made-up cause or judgement with none of those would be shown.
- **Time zones:** timestamps are assumed to be local time.

## 13. Interpretations (copied into the README)

These are notes, not decisions. Where the instructions leave something open, each item records the reading we went with and why it matters. Any of them can be vetoed.

1. **A week runs Monday to Sunday and is named by its Monday,** as in "week of 2026-10-05". The instructions give a date range but never define a week. The range runs from Monday 10-05 to Sunday 11-15, which is exactly six such weeks. Every weekly total depends on this: with Sunday-to-Saturday weeks, weekend sessions would land in different weeks.
2. **The data is one export covering all six weeks, not six weekly exports.** `data/` holds one copy of each file. Six exports would have to be merged and de-duplicated across files, which is Pipeline work.
3. **The note covers the last complete week,** Monday 11-09 to Sunday 11-15, as if it were run on Monday 11-16. "Every Monday" suggests the director looks back at the week just finished. The report still shows all six weeks.
4. **Falling behind is judged for centers and for clients,** because the request asks "which centers and clients". A center can look fine overall while a few of its clients are far short.
5. **A number in the note is wrong unless it matches our result for the same center or client, week and metric.** So a true number attached to the wrong center is wrong. A false claim that someone is behind is also wrong, even with no number. The narrow reading, "the number appears somewhere in our results", would let "Center A delivered 120 h" through when 120 is Center B's figure.
6. **"From a new export" (S6) means pointing the tool at a fresh, complete set of the five files and rerunning from scratch.** Nothing is merged with earlier exports. Merging exports safely is the Pipeline deep dive, which we didn't pick.
7. **Scheduled hours include every booked session, whatever its outcome.** The instructions say sessions "are scheduled, then completed, cancelled, or marked as a no-show", so a cancelled session was still scheduled. This lets the gap split into "not booked" and "booked but not delivered".

## 14. Corrections log (feeds the README's "AI got something wrong")

1. **Stage 1, S4's check didn't cover its own criterion.** The criterion promised a note that "says where to look first", but the check only tested the numbers, so a note that opened with a center doing fine would have passed. **Caught by:** the user, reviewing Stage 1. **Fix:** check (2) was added.
2. **Stage 3, P9: the overlap rule would have counted the same hours twice.** For overlapping sessions, I recommended counting each session ID in full and flagging the overlap. That counts a client's overlapping time twice, which overstates delivered hours by 422 h (7.4%). I had asked "which record is real?" when the director's question is "how many hours did the client receive?". **Caught by:** the user, who asked how each kind of overlap should count (keep the longer session; count 08:00–11:00 plus 10:00–12:00 as 4 h). **Fix:** delivered hours are now the client's time in completed sessions, with overlapping time counted once.
3. **Stage 4, gap split: the two parts didn't always add up to the hours short.** I defined booked but not delivered as scheduled − delivered. For a client booked above their authorized hours, that's bigger than the hours short: 5.0 h short was split as 0.0 h not booked + 7.0 h booked but not delivered, so the note's share phrase would have been wrong too. No client-week in the real data is booked above its authorized hours, so today's numbers weren't affected. **Caught by:** me, in the end-to-end walkthrough the user asked for. **Fix:** booked but not delivered = hours short − not booked. Booking above authorized hours is flagged to the director, as the user asked.
4. **Stage 4, "may clear" counted the same time twice.** I added delivered and not-recorded hours. When a not-recorded session sits on the same time as a completed one, recording it later adds nothing, because overlapping time counts once. CL0030 (week of 11-09) was marked "may clear" but can't clear: S101505 (not recorded) is the same Monday 08:00 slot as S101499 (completed). My reference count of 7 should have been 6. **Caught by:** me, checking the real data during the walkthrough. **Fix:** may clear uses completed plus not-recorded time, with overlapping time counted once.
5. **Stage 4, check d had no target when no center is behind.** In such a week every note would fail check d, so the director would get a banner instead of a note in a good week. **Caught by:** me, during the walkthrough. **Fix:** check d falls back to the top-ranked client.
6. **Stage 6, three choices were coded without a test.** In `clean`, no readable last-updated time stops the run, and an unreadable one counts as the newest record. In `tables`, a center week with no authorized hours shows no % and isn't behind. None of the three was in the test list, and I added them while writing the code instead of raising them. **Caught by:** the user, who asked why no test covered one of them. **Fix:** a hand-worked test for each, checked by removing its code and seeing it fail.
7. **Stage 6, "weeks behind" was easy to misread.** S3 promised the lists of who's behind "each week", but §7 lists them for the last week only, and the code followed §7. On the page, "6 of 6" sat under "week of 9 Nov 2026", so it read as if it were about that week, when it counts all six. **Caught by:** the user, reviewing the first real report, who asked what "6 of 6" meant. **Fix:** S3 now says last week. Each table covers one time frame, named in its heading: the lists of who's behind give last week's figures only, and the history sits in week-by-week tables where each cell is that week's delivered %. My first fix put six weeks of marks in the same rows as one week's figures, which was just as confusing; the user caught that too.
8. **Stage 6, data quality showed our processing labels, not what the director needs.** Lines like "status spelling: 1487" named a step in our code. They didn't say what was wrong in the export or whether it changed the numbers. **Caught by:** the user. **Fix:** the section now sorts each problem into not counted, counted but worth a look, and corrected with no effect, in plain words with its count.

9. **Stage 6, the note checker let made-up words through.** I designed checks a and e as lists of words to reject, so anything not on a list passed: a made-up cause ("a scheduling problem"), a trend ("up from last week"), advice ("consider adding sessions"), a number written another way ("VI", "hundreds"), or a name in other capitals ("NORTHSIDE is behind.", a false "behind" claim). On the real cards, 35 of 47 false claims and 1,035 of 3,000 random words slipped into the correct note were shown. Numbers written in digits were safe: no changed digit or swapped phrase got through. **Caught by:** the independent review, which found the capitals case, then the user, who asked why a wrong "behind" could ever be shown and had the checker audited. **Fix:** names count in any capitals, and check a also catches a number written any other way (VI, ½, hundreds) or with a sign added. Check e is gone: its lists could never hold every cause or judgement, so those aren't checked (§8, limit). My first fix went too far; see 10.

10. **Stage 6, my first fix for 9 turned the note into a template.** To close 9, I let Claude write nothing outside card phrases and names but "and", "Open" and punctuation. That stopped every made-up word, but Claude could then only pick, order and join phrases. I reported the test results without saying plainly what the fix cost, and that trade-off was the user's to make. **Caught by:** the user, who asked what the LLM still did. **Fix:** Claude writes in its own words again, and check a guards only numbers, shares, quantifiers and negations, which are short, closed lists. On the real cards, the real note still passes with 25 numbers checked; all 576 one-digit changes and every phrase moved to the wrong name are rejected; 2,000 random correct notes pass. A made-up cause or judgement with no number in it is shown.
