# Session Hours by Center

One command turns the CSV exports into `out/report.html`, with a weekly note that Claude drafts and code checks. It needs Python 3.10+, plus Claude credentials for the note.
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
brew install anthropics/tap/ant && ant auth login   # sign in to Claude, for the note
# or instead: export ANTHROPIC_API_KEY=your-key (from platform.claude.com/settings/keys)
.venv/bin/python -m session_report --data data --out out && open out/report.html
.venv/bin/python -m pytest                          # Claude is faked in tests
```

## Falling behind

**Behind** means delivering **under 80% of authorized hours**, the care a client is approved for, in a week. A percentage treats 10 h and 35 h clients fairly. On this data, 90% flags every center every week, and 70% lets 30% of care go missing. Each gap splits into *not booked* and *booked but not delivered*, ranked by hours short.

## Problems in the data

| Problem | What the code does |
|---|---|
| Status spelled 10 ways (1,487 rows) | Reads each as one of 4 statuses |
| Harbor durations in seconds (311) | Converts them to minutes |
| Duplicate session IDs (142) | Keeps the newest record |
| Client not on the roster (5) | Sets them aside and lists them |
| Blank center (14) | Uses the client's home center |
| Still "scheduled" after its start (18, 43.0 h) | Booked but not delivered, flagged |
| Overlapping bookings for a client (401 pairs) | Counts the time once (not +422.5 h) |
| Authorization changes mid-week (7) | Prorates by day |
| Authorized, but no sessions (3) | Shown every week anyway |

All 3,047 rows are accounted for: 2,900 counted, and 147 set aside with a reason.

## How the numbers were checked

- **Hand-worked tests, written first,** on a small made-up export (`planning/WALKTHROUGH.md`). Real results match throwaway scripts from planning (`planning/PLAN.md` §11).
- **Independent review:** no wrong numbers found, but the note checker let made-up words through. Fixed.
- **The note:** Claude sees only exact phrases from the tables. The checker ticks off each phrase and name, and anything left but "and" and "Open" fails. A failed draft gets one retry, then a banner.

## Not done, and what's next

- **Error handling and logging:** catch failures where they happen, and log each step per record.
- **Change since last week:** keep each week's results, so the report and the note show whether a center is catching up or slipping.
- **Evals for the note:** turn each failed draft in `out/note_log.json` into a case that reruns on every prompt or model change.

Interpretations: `planning/PLAN.md` §13. How I used AI: `AI_USAGE_SUMMARY.md`.
