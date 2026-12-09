# Session Hours by Center

One command turns the CSV exports into `out/report.html`, with a weekly note that Claude drafts and code checks. It needs Python 3.10+; without Claude credentials, it skips the note. A region filter under the note narrows the lists of who's behind and all centers to one region; the note and data quality always cover all regions.
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
brew install anthropics/tap/ant && ant auth login   # sign in to Claude, for the note
# or instead: export ANTHROPIC_API_KEY=your-key (from platform.claude.com/settings/keys)
.venv/bin/python -m session_report --data data --out out && open out/report.html
.venv/bin/python -m pytest                          # Claude is faked in tests
```

## Falling behind

A center or client is **behind** when it delivers **under 80% of its authorized hours** in a week. A percentage treats a 10 h and a 35 h client alike; on this data, 90% flags every center every week, and 70% would pass a center missing 30% of its care. Those behind are ranked by hours short, each gap split into *not booked* and *booked but not delivered*.

## Problems in the data

| Problem | What the code does |
|---|---|
| Status spelled 10 ways (1,487) | Reads each as one of 4 statuses |
| Harbor durations in seconds (311) | Converts them to minutes |
| Duplicate session IDs (142) | Keeps the newest record |
| Client not on the roster (5) | Sets the session aside and lists it |
| Blank center (14) | Uses the client's home center |
| Still "scheduled" after its start (18, 43.0 h) | Counts as booked but not delivered, flagged |
| Overlapping bookings for a client (401 pairs) | Counts the time once (not +422.5 h) |
| Authorization changes mid-week (7) | Prorates by day |
| Authorized, but no sessions (3) | Listed every week at 0% delivered |

All 3,047 rows are accounted for: 2,900 counted, and 147 set aside with a reason.

## How the numbers were checked

- **Clean stage at intake:** each export is analyzed and cleaned before anything is counted, so the numbers come only from data we trust, and the report shows what was corrected or set aside, and why.
- **The note's guardrails:** Claude writes from phrases the code computed and never sees the data. A checker blocks any number or "behind" claim that doesn't match the code, so a wrong number never reaches the director.
- **Tested:** fake replies with an invented number, a number on the wrong center or a false "behind" claim are all rejected. In the real run, all 25 note numbers matched the report.

## Not done, and what's next

- **Error handling and logging:** log each step and catch errors, so nothing crashes or fails silently.
- **Change since last week:** store each week's results, so the report shows the trend.
- **Evals for the note:** turn each failed draft into a test case, so the same failure won't happen again.

Assumptions, like Monday-to-Sunday weeks: `planning/PLAN.md` §13. How I used AI: in the email.
