# Implementation plan

How we build what PLAN.md describes: what gets built, how to run it, how each commit is made, and the commits in build order with their tests.

## 1. What we build

The package is `session_report/`, laid out as in PLAN.md §9.
- **Data:** every table is a list of frozen dataclasses, held in memory for one run.
- **Hours:** kept as exact `Fraction`s and rounded only for display.

| File | What it does | Main entry point |
|---|---|---|
| `load.py` | Reads the five CSVs as text, with each center's region spelled one way. Stops on a missing file or column, or on a bad master-data row. | `load(data_dir) -> Export` |
| `clean.py` | Applies the §3 rules to the session rows. | `clean(export) -> Cleaned`, holding `sessions`, `ledger` and `export_time` |
| `tables.py` | Builds the client and center tables, with proration, overlaps, flags and ranking. | `build_tables(export, cleaned) -> Tables`, holding `weeks`, `client_weeks` and `center_weeks` |
| `cards.py` | Writes the note's cards for the last week. | `build_cards(export, cleaned, tables) -> Cards`: the overall card, center and client cards, every name in the data, and the ranking |
| `note.py` | Runs the checks, the retry and the banners, writes the log, and makes the real Claude call. | `check(reply, cards) -> CheckResult` · `write_note(cards, ask, log_path) -> NoteOutcome` · `ask_claude(prompt) -> str` |
| `report.py` | Writes the report page, with the region filter, and formats numbers for display. | `render(export, cleaned, tables, outcome) -> str` |
| `__main__.py` | The one command. | `python -m session_report --data data --out out` |

`write_note` takes the Claude call as its `ask` argument, so tests pass in a fake and only the final run uses `ask_claude`.

**Test data** (in `tests/data/`)
- `sample_export/`: a small made-up export of five CSVs, worked through by hand in WALKTHROUGH.md §1.
- `sample_cards.py`: the cards that export should produce, written out by hand (WALKTHROUGH.md §5.1).
- A test uses the sample export where it covers the rule. Otherwise it uses a few made-up rows.
- Every expected value is worked out by hand.

## 2. Setup and commands

```bash
git init
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt               # anthropic and pytest, pinned
.venv/bin/python -m pytest                              # run every test
.venv/bin/python -m session_report --data data --out out   # build out/report.html
```

- **`.gitignore`:** `out/`, `.venv/`, `__pycache__/`, `.pytest_cache/`, `.DS_Store`, `instructions.md` and `instructions.pdf`. The last two are the exercise packet, not our work.
- **GitHub:** the public repo `session-hours-report`. `main` holds only the `planning/` docs. Commits 1 to 9 go on the `build` branch, each pushed with a link to its diff, and the pull request into `main` opens after commit 9. Commits 10 and 11 (the region filter) go on the `region-filter` branch the same way, with a pull request after commit 11.
- **`data/` is committed unchanged,** so the command runs from a fresh clone.
- **Credentials for the real call (after the final review) are set by you.** Run `ant auth login`, or set `ANTHROPIC_API_KEY`. Neither is set up on this machine yet.

## 3. How each commit is made

**One commit per file, in build order,** with two exceptions:
- `note.py` takes two commits. Its checker core is the riskiest part, so it's built first; the rest comes after the report.
- `report.py` and `__main__.py` share one commit, because `__main__` is a few lines of glue.
- The region filter changes `load.py` and `report.py` in one commit, because the filter needs both and each change is a few lines.

For each commit:
1. **Write all of its tests** (listed in §4).
2. **Run them and see them all fail.** If one passes before any code is written, say so. Then either it's redundant and gets dropped (with your OK), or earlier code already covers it, which the commit message notes.
3. **Write the code,** following "How the code is written" below.
4. **Run the whole suite.** Everything must pass.
5. **Review the changes,** using "Review before each commit" below. Fix what it finds and run the suite again. Then say in one line what the review found.
6. **Commit** the tests and the code together.

**How the code is written**
- **Only what the tests and PLAN.md ask for.** Each function carries out a rule as PLAN.md states it: nothing speculative, and no options nobody uses.
- **One home for each rule.** A rule or definition lives in exactly one function, and everything else calls it. For example, one interval union serves scheduled, delivered and may-clear hours; one formatter serves hours and percentages; one map serves statuses. No logic is copied.
- **Small functions with plain inputs and outputs.** Only three places touch files or the network: `load.py` reads the CSVs, `note.py` calls Claude and writes the run log (PLAN.md §9), and `__main__.py` writes the report. Everything else takes values and returns values.
- **Names use PLAN.md's words** (`authorized_h`, `not_booked_h`, `may_clear`), so the code reads like the plan.
- **Comments only where the code can't speak for itself:** why a rule exists, or a choice that isn't obvious, with its PLAN.md reference. For example: `# P3: if the newest record is unreadable, set the session aside; never fall back to stale data`. No comments that repeat the code, and no commented-out code.
- **Errors are loud.** When the run stops, the message names the file, the row and the reason. Nothing fails silently.

**Review before each commit** (read the whole `git diff`)
- Every change traces to a test in this commit and a rule in PLAN.md. Anything else is removed.
- No logic repeats something that already exists in the code.
- Names are clear, functions are short, and nothing is clever for its own sake.
- Only the crucial comments are there.
- No existing test was changed, and every expected value is the hand-worked one.

Rules that apply throughout:
- Expected values are worked out by hand, never copied from what the code prints.
- Never edit a test to make it pass. If a test looks wrong, stop and raise it.
- Smoke tests (marked `# smoke`) are written straight after the code they cover.
- A test that expects a note to pass uses a whole valid note: the walkthrough's correct note plus the sentence under test. A rejection test may use a lone sentence, since it only asks whether one check fails.
- Claude is always faked in tests.
- A bug found later, for example when the real-data run disagrees with PLAN.md §11, goes into the commit that built the code, with a test that reproduces it.

## 4. Commits, in build order

| # | Commit message | Tests |
|---|---|---|
| 1 | `setup: repo, requirements and test data` | — |
| 2 | `note: the checker core (checks a, b, c)` | 15 |
| 3 | `load: read the export, stop on bad master data` | 5 |
| 4 | `clean: the §3 rules, sessions and ledger` | 23 |
| 5 | `tables: client and center weeks, behind, may clear and ranking` | 27 |
| 6 | `report: the report page and the command` | 6 |
| 7 | `cards: the note's cards` | 14 |
| 8 | `note: remaining checks, retry, banners, log and the Claude call` | 18 |
| — | Final review, then the one real run | — |
| 9 | `docs: README` | — |
| 10 | `plan: region filter` | — |
| 11 | `report: filter by region` | 4 |

That's 9 commits and 108 tests: 101 written first and seen failing (check d's nobody-behind test only once its code is removed), 4 added after their code and seen failing when that code is removed (PLAN.md §14), plus 3 smoke tests. The region filter (commits 10 and 11) adds 4 tests, written first and seen failing, for 112. A fix for a bug found by the final review or the real run goes into the commit that built the code. Inside each commit, the tests are grouped by the rule they protect, with a `#` line giving the rule and why it matters.

**Checkpoints**
- **After commit 2:** a correct note passes, and every wrong note is rejected.
- **After commit 4:** the walkthrough's 39 rows balance.
- **After commit 5:** the walkthrough's tables come out exactly.
- **After commit 6:** run on the real data and compare with PLAN.md §11. **The core report works.**
- **After commit 8:** the note slot works with a fake Claude.
- **After the final review:** the one real run on the real data. Every number in the note is checked by hand against the report (S4(3)), and one center-week is traced by hand from the raw rows (S2).

### 1 · `setup: repo, requirements and test data`

Adds the repo, `.gitignore`, `requirements.txt`, the virtual environment and the test data. `pytest` runs, with no tests yet.

### 2 · `note: the checker core (checks a, b, c)`

Builds `note.check`. It splits a reply into sentences, ticks off card phrases and card names, then checks what's left over, who owns each phrase, and who is named.
```
# A correct note passes: rejecting one would turn every week into a banner
test('passes a correct note unchanged and counts the numbers it checked')

# Check a: no number or claim word outside a card phrase (S4(1))
test('rejects a number that is on no card')
test('rejects a share phrase that is on no card')
test('rejects a number word outside a card phrase')
test('rejects a negation outside a card phrase')
test('rejects a quantifier outside a card phrase')
test('rejects a client written any other way than its card name')

# Check b: a true number next to the wrong name is wrong (S4(1), Interpretation 5)
test('rejects a phrase that belongs to a different center or client')
test('rejects a phrase shared by other cards when the named one does not have it')
test('rejects a center or client phrase in a sentence that names no one')
test('rejects an overall phrase in a sentence that names a center or client')
test('passes a sentence naming several clients when each one owns every phrase')
test('rejects a sentence naming several clients when one of them does not own a phrase')

# Check c: naming someone without a card is a false "behind" claim (S4(1))
test('rejects an on-track center named outside the overall on-track phrase')
test('rejects naming a client who has no card')
```

### 3 · `load: read the export, stop on bad master data`

Builds `load.load`.
```
# §3: dropping a master row would silently drop a client or an authorization
test('stops on a master-data row with a blank field')
test('stops on a duplicate master-data ID')
test('stops on a master-data ID that points to nothing')
test('stops on a master-data date or number that does not parse')

# §3: a missing input stops the run
test('loads the five CSVs as text, and stops if a file or column is missing')   # smoke
```

### 4 · `clean: the §3 rules, sessions and ledger`

Builds `clean.clean`.
```
# P1: matching only "completed" finds about half the completed rows
test('maps every status spelling in the export to completed, cancelled, no_show or scheduled, counting a fix when the spelling changes')
test('sets aside an unknown status')

# P2: read as minutes, Harbor's seconds would show 40,074 h instead of about 1,276 h
test('keeps durations from 15 to 480 as minutes')
test('converts durations given in seconds to minutes, counting a fix')
test('sets aside a duration that is neither 15 to 480 minutes nor the same in seconds')

# §3: never guess silently
test('sets aside a session whose start does not parse')
test('sets aside a session whose last-updated time does not parse')

# P3: 142 IDs appear twice, and counting both would double their hours
test('keeps one of two identical rows and sets the other aside as an exact copy')
test('keeps the newest record of a session and sets older ones aside')
test('sets aside both records when they share an update time but differ')
test('sets aside the whole session when its newest record is unreadable, instead of using an older one')
test('treats an unreadable last-updated time as the newest record, instead of using an older one')

# P4: 18 real sessions (43.0 h) are still "scheduled" after their start; neither delivered nor missing
test('takes the export time as the latest last-updated time')
test('stops when no last-updated time parses, because the export time is unknown')
test('marks a scheduled session not recorded when it started before the export time')
test('marks a scheduled session upcoming when it starts after the export time')

# Interpretation 1: every weekly total depends on weeks running Monday to Sunday
test('puts each session in the Monday-to-Sunday week of its start')

# P6: these sessions have no authorized hours to count against
test('sets aside a session for a client who is not on the roster')
test('sets aside a session in a week with no authorization for its client')
test('keeps a session in a week that has an authorization, even on a day before it starts')

# P7: 14 real sessions have a blank center
test('assigns a session with a blank center to its client home center, counting a fix')
test('assigns a session whose center disagrees to its client home center, counting a fix')

# S2: rows read = rows used + rows set aside, with a count for each reason
test('balances rows read against rows used plus rows set aside, with a count for each reason')
```

### 5 · `tables: client and center weeks, behind, may clear and ranking`

Builds `tables.build_tables`.
```
# S1 and P5: every week appears, and three real clients have authorizations but no sessions
test('includes every week from the first session to the last, even a week with no sessions')
test('gives an authorized client with no sessions a row each week, with zero scheduled and delivered')
test('gives a client no row in a week without an authorization')
test('builds rows only for the report weeks, even when authorizations run longer')

# P8: seven real authorizations change partway through a week
test('prorates authorized hours by day when the weekly rate changes midweek')

# P9: counting overlaps twice adds 422 h (7.4%)
test('counts overlapping completed time once in delivered hours')
test('counts overlapping booked time once in scheduled hours, whatever the statuses')
test('counts every status in scheduled hours but only completed sessions in delivered hours')
test('counts overlapping pairs, and the delivered hours they would add if counted twice')

# §5: the two parts of the gap always add up to the hours short
test('splits hours short into not booked and booked but not delivered')
test('puts all of the hours short in booked but not delivered, and flags booked over authorized, when booked hours exceed authorized')
test('puts all of the hours short in not booked when a client has no sessions')
test('floors hours short at 0 when delivered is above authorized')

# §6 and S3: just below, exactly at and just above the 80% line
test('marks a client just below 80% as behind')
test('does not mark a client at exactly 80% as behind')
test('does not mark a client at exactly 80% as behind when authorized hours are prorated by day')
test('does not mark a client just above 80% as behind')

# S1: every center appears every week, and a blank says why it's blank
test('gives a center with no authorized hours no delivered %, and does not mark it behind')

# §6: time that's already delivered can't count again
test('marks a client behind as may clear when completed plus not-recorded time reaches 80%')
test('does not count not-recorded time that overlaps delivered time toward may clear')
test('never marks a client who is not behind as may clear')

# §4: a center figure is the sum of its clients, and whether it's behind comes from its totals
test('sums center figures from its clients, without netting one client against another')
test('judges whether a center is behind from its totals')
test('counts the weeks each center and client was behind')

# §6: the ranking says where to look first, and gives check d its target
test('ranks those behind by most hours short, then by lower delivered %')
test('breaks a full ranking tie with the lower ID')
test('does not rank a center or client that is not behind')
```

### 6 · `report: the report page and the command`

Builds number formatting, `report.render` and `__main__`. Then comes the first run on the real data, compared with PLAN.md §11.
```
# §5: a row that's behind never shows "80%", and fractions print as hours
test('rounds percentages down, so a row that is behind never shows 80%')
test('shows hours to one decimal, never as a fraction')

# S2: hand-worked answers on a small made-up dataset match exactly
test('turns the hand-worked export into exactly its hand-worked tables')
test('writes report.html with all six sections, with a note or a banner in the slot')   # smoke

# S3 and §6: every number sits under the week it's for, so a count over all weeks isn't read as one week's
test('shows the clients behind and every center week by week, with the delivered % of each week, shaded when behind')

# S2: the director can see what's wrong in the export and whether it changes the numbers
test('sorts data problems into not counted, worth a look and corrected, each with its count')
```

### 7 · `cards: the note's cards`

Builds `cards.build_cards`.
```
# §8: the checker trusts the cards, so a wrong phrase on a card can't be caught later
test('writes a card with exactly the right phrases for each center that is behind')
test('leaves out the no-recorded-outcome phrase for a center that has none')

# §8: a share phrase in the wrong band is a wrong claim
test('describes not booked when it is the larger part of the gap')
test('describes booked but not delivered when it is the larger part of the gap')
test('puts a share of exactly 60% in "most"')
test('puts a share of exactly 90% in "almost all"')
test('uses "all" when the share is 100%')
test('describes not booked when the gap splits evenly')

# §8: the only client numbers the note can use
test('writes a card with exactly the right phrases for each client behind, named by ID and home center')
test('adds "no sessions this week" for a client with sessions only in earlier weeks')
test('writes cards only for the top 10 clients behind')

# §8: the note's headline numbers
test('writes the overall card with exactly the right phrases')
test('counts sessions with no recorded outcome in the last week only')
test('leaves out the on-track phrase when every center is behind')
```

### 8 · `note: remaining checks, retry, banners, log and the Claude call`

Builds checks 0, d and f, widens check a to numbers written any way, matches names in any capitals, `note.write_note`, the note in the report's slot, the run log, and `ask_claude`. `tests/conftest.py` fakes the command's Claude call in every test, so no test can reach Claude once you're signed in.
```
# Check 0 (S5): a malformed reply is never shown
test('rejects a reply that is plain text')
test('rejects JSON without bullets, or with a bullet that is not text')
test('rejects a reply with no bullets or more than 6')

# Check f (§8): 150 words or fewer
test('passes a note of 150 words and rejects one of 151')

# Check d (S4(2)): the note says where to look first
test('rejects a note whose first name is not the top-ranked center')
test('rejects a note that names no one when someone is behind')
test('requires the top-ranked client first when no center is behind')
test('passes a note that names no one when nobody is behind')

# Check a, widened (S4(1)): a number written any way; Claude's other words are its own
test('passes Claude’s own words when they hold no number or claim word')
test('rejects a number not written in digits')

# Check c, widened (S4(1)): names count in any capitals
test('rejects an on-track center named in other capitals')

# §8 and S5: one retry; a failed draft is never shown; the report still arrives
test('shows the note with its count of numbers checked when the first reply passes')
test('retries once with the draft and the failed checks, and shows the retry when it passes')
test('shows the banner, and never the draft, when both replies fail')
test('shows the banner without a retry on a refusal')
test('shows the banner without a retry on an API error')
test('shows "AI note not run" and never calls Claude when there are no credentials')

# §8: every note run is recorded, so we can learn from failures
test('writes the run log with the cards, each reply, each check result and the outcome')   # smoke
```

**`ask_claude`**
1. Before writing the call, read the SDK docs: the claude-api skill's `python/claude-api/README.md`.
2. Write `ask_claude` to PLAN.md §8: `claude-opus-5-5`, structured JSON, effort `medium`, refusal fallback `"default"`. Tests always fake it.

### Final review

All the code is in. Each commit's review saw one diff. This review reads the whole package, to catch what only shows between files: a rule carried out in two places, a value one file computes and another works out again, or a PLAN.md rule that no file keeps. It comes before the real run, so the real note is made by reviewed code and no fix can leave it stale.

**One independent reviewer reads the whole codebase.** It's a fresh agent that gets the code, PLAN.md and this plan, but not my reasoning, so it doesn't inherit my blind spots. It answers four questions:
- **Plan:** is every rule in PLAN.md §3 to §8 carried out exactly as written, protected by a test, with nothing extra?
- **Numbers:** is there an input that makes a number in the report wrong? Proration, overlaps, week edges, rounding, ranking ties, may clear.
- **Note:** can a reply pass every check and still state a wrong number or a false claim? Tried against `check` with real cards.
- **Structure:** do the files fit together as §1 and §3 say: one home for each rule, files and network touched only in the three places, clear names, only crucial comments?

It reports only real defects, each with evidence: the input and the wrong output, or the two places that repeat a rule. No style notes.

**Each finding is checked before anything changes:**
- A bug is real only when a new test reproduces it. That test and the fix go into the commit that built the code, with the whole suite passing.
- Repeated logic is merged into one home, with the suite passing before and after, in its own `review: …` commit.
- A finding that doesn't hold up is dropped, with one line on why.
- I tell you what the reviewer found, what was fixed and what was dropped.

### The one real run

1. Run the command on the real data with real credentials. It may send 2 requests, if the first draft fails and gets its retry.
2. If a request fails because of our own bug, fix it in the commit that built the code and run once more. Log that in PLAN.md's corrections log.
3. Check every number in the note against the report by hand (S4(3)), and trace one center-week by hand from the raw rows (S2).

### 9 · `docs: README`

Covers everything in PLAN.md §10's README list.

### 10 · `plan: region filter`

The director asked for a filter by region. PLAN.md gets S7, the region spelling rule (§3), the region's definition (§5), the filter as report section 2 (§7), the page's one script (§9) and the limits (§12). WALKTHROUGH.md gives the sample centers their regions.

### 11 · `report: filter by region`

`load.py` reads each center's region, spelled one way, into `Export.center_regions`. `report.py` tags each row of the lists of who's behind and all centers with its region, and adds the filter under the note. The four tests that build an `Export` by hand get `center_regions` in their setup, and nothing else changes in them. One README line covers the filter.
```
# §3: a blank region would drop a center from every region's view
test('stops on a center with a blank region')

# §3: "north " and "North" are one region, so the filter never shows half of one
test('reads one spelling per region, whatever its capitals and spaces')

# §7 and S7: the director picks a region right under the note
test('puts the region filter right under the note, with All regions, then each region A–Z')

# S7: a region shows only its own centers and clients, with numbers unchanged
test('tags each row in the lists of who is behind and all centers with its home center region, and no other row')
```

**Checked by hand in the browser,** since pytest can't run the script:
- On the real data, each region shows exactly the rows of its centers (§3) on the all-regions page, with the same numbers.
- On the sample export with North picked, the centers behind say "None in this region." (WALKTHROUGH.md §4).
- With JavaScript off, every row shows.
