# Walkthrough: one tiny export through the whole plan

A made-up export small enough to check by hand, run through every step of PLAN.md:

**load → clean → tables → report → note**

Every number was worked by hand and then recomputed by a throwaway script; they all match. Section 6 shows the same note step on the real data.

---

## 1. The export

**centers:** C1 Alder (North) · C2 Birch (South)
**clients:** CL01, CL02 → Alder · CL03, CL04, CL05 → Birch
**therapists:** T1–T3. No figure uses them.

**authorizations**

| client | h/week | from | to |
|---|---|---|---|
| CL01 | 7 | 1 Oct | Tue 3 Nov |
| CL01 | 14 | Wed 4 Nov | 31 Mar |
| CL02 | 10 | 1 Oct | 31 Mar |
| CL03 | 8 | 1 Oct | 31 Mar |
| CL04 | 10 | 1 Oct | 31 Mar |
| CL05 | 14 | Mon 9 Nov | 31 Mar |

**sessions:** 39 rows over 2 weeks: **W1** = week of Mon 2 Nov, **W2** = week of Mon 9 Nov. Only the columns that matter are shown.

| row | id | client | start | minutes | status | note |
|---|---|---|---|---|---|---|
| 1 | S01 | CL01 | Mon 2 Nov 09:00 | 120 | Completed | |
| 2 | S02 | CL01 | Wed 4 Nov 09:00 | 180 | completed | |
| 3 | S03 | CL01 | Wed 4 Nov 11:00 | 120 | COMPLETE | overlaps S02 |
| 4 | S04 | CL01 | Thu 5 Nov 09:00 | 210 | completed | |
| 5 | S05 | CL01 | Fri 6 Nov 14:00 | 120 | cancelled | |
| 6 | S06 | CL02 | Tue 3 Nov 10:00 | 10800 | completed | in seconds |
| 7 | S07 | CL02 | Thu 5 Nov 10:00 | 180 | completed | |
| 8 | S07 | CL02 | Thu 5 Nov 10:00 | 180 | completed | same as row 7 |
| 9 | S08 | CL02 | Sat 7 Nov 09:00 | 120 | Completed | center says C2 |
| 10 | S09 | CL04 | Mon 2 Nov 13:00 | 120 | no-show | center blank |
| 11 | S10 | CL04 | Wed 4 Nov 13:00 | 180 | completed | |
| 12 | S11 | CL04 | Fri 6 Nov 13:00 | 180 | scheduled | updated 30 Oct |
| 13 | S11 | CL04 | Fri 6 Nov 13:00 | 180 | Completed | updated 6 Nov |
| 14 | S12 | CL05 | Thu 5 Nov 10:00 | 120 | completed | before CL05's authorization |
| 15–19 | S13–S17 | CL01 | Mon–Fri 9–13 Nov 09:00 | 180, 180, 120, 120, 120 | Wed cancelled, rest completed | |
| 20–23 | S18–S21 | CL02 | Mon, Wed, Thu, Fri 14:00 | 180, 180, 120, 120 | completed | S21 updated **Sun 15 Nov 09:00** (latest) |
| 24 | S22 | CL04 | Mon 9 Nov 13:00 | 180 | Completed | |
| 25 | S23 | CL04 | Tue 10 Nov 13:00 | 120 | canceled | |
| 26 | S24 | CL04 | Wed 11 Nov 13:00 | 120 | no_show | |
| 27 | S25 | CL04 | Thu 12 Nov 13:00 | 120 | COMPLETE | |
| 28 | S26 | CL04 | Fri 13 Nov 13:00 | 180 | scheduled | never updated |
| 29 | S27 | CL05 | Mon 9 Nov 09:00 | 180 | completed | |
| 30 | S28 | CL05 | Mon 9 Nov 09:00 | 180 | scheduled | same slot as S27, never updated |
| 31 | S29 | CL05 | Wed 11 Nov 09:00 | 180 | completed | |
| 32 | S30 | CL05 | Fri 13 Nov 09:00 | 180 | completed | |
| 33 | S31 | CL99 | Wed 11 Nov 10:00 | 120 | completed | unknown client |
| 34 | S32 | CL01 | Sat 14 Nov 10:00 | 5000 | completed | |
| 35 | S33 | CL04 | Sat 14 Nov 10:00 | 2h | completed | |
| 36 | S34 | CL02 | Sat 14 Nov 13:00 | 120 | attended | |
| 37 | S35 | CL02 | `11/12/2026 9:00` | 120 | completed | |
| 38 | S36 | CL01 | Sat 14 Nov 13:00 | 120 | completed | same time as row 39 |
| 39 | S36 | CL01 | Sat 14 Nov 13:00 | 120 | cancelled | same time as row 38 |

CL03 has no sessions.

---

## 2. Clean

**Export time** = the latest `last_updated` = Sun 15 Nov 09:00.

| rule | rows | result |
|---|---|---|
| P1 status spelling | 1, 3, 9, 10, 13, 24, 25, 27 | **fixed** → completed / no_show / cancelled |
| P1 unknown status | 36 ("attended") | **set aside**: unknown status |
| P2 seconds | 6 (10800) | **fixed** → 180 min |
| P2 not readable as minutes or seconds | 34 (5000), 35 ("2h") | **set aside**: implausible duration |
| unreadable timestamp | 37 | **set aside** |
| P3 duplicates | 8 (copy of row 7) | **set aside**: exact copy |
| | 12 (row 13 is newer) | **set aside**: older record |
| | 38, 39 (same update time, different status) | **set aside**: conflicting records |
| P4 still "scheduled" after its start | 28, 30 | **flagged**: not recorded |
| P6 unknown client | 33 | **set aside**: client not on roster |
| P6 no authorization that week | 14 | **set aside** |
| P7 center | 10 (blank), 9 (says C2) | **fixed** → the client's home center |
| P9 overlapping time | 2 + 3, 29 + 30 | **flagged**: overlap, counted once in tables |

**Output: `sessions`**, 29 rows (C completed · X cancelled · NS no_show · NR not recorded):

| client | W1 | W2 |
|---|---|---|
| CL01 | Mon 09–11 C · Wed 09–12 C · Wed 11–13 C · Thu 09–12:30 C · Fri 14–16 X | Mon 09–12 C · Tue 09–12 C · Wed 09–11 X · Thu 09–11 C · Fri 09–11 C |
| CL02 | Tue 10–13 C · Thu 10–13 C · Sat 09–11 C | Mon 14–17 C · Wed 14–17 C · Thu 14–16 C · Fri 14–16 C |
| CL03 | none | none |
| CL04 | Mon 13–15 NS · Wed 13–16 C · Fri 13–16 C | Mon 13–16 C · Tue 13–15 X · Wed 13–15 NS · Thu 13–15 C · Fri 13–16 NR |
| CL05 | none (no authorization) | Mon 09–12 C · Mon 09–12 NR · Wed 09–12 C · Fri 09–12 C |

**Output: `ledger`**, 27 rows: 10 set aside, 11 fixes, 6 flags.

**Balance:** 39 read = 29 used + 10 set aside ✓

---

## 3. Tables

### How the numbers are made (four examples)

**CL01, W1**
- **Authorized:** 7 h/week on Mon–Tue, 14 h/week from Wed. 7×2/7 + 14×5/7 = **12.0**
- **Scheduled:** 2 + 4 (09–12 and 11–13 overlap, counted once) + 3.5 + 2 = **11.5**
- **Delivered:** 2 + 4 + 3.5 = **9.5**. Counting the overlap twice would give 10.5, which is on track.
- **Delivered %:** 9.5 / 12 = 79.2%, shown **79%**. Behind, because the line is 9.6.
- **Short:** **2.5**, split into not booked **0.5** + booked but not delivered **2.0**.

**CL02, W1**
- 8.0 / 10.0 = exactly 80%, so **not behind**.

**CL04, W2**
- **Booked over authorized:** scheduled **12.0**, authorized **10.0**, so booked **2.0 h over**.
- **Delivered:** **5.0** (50%), so behind.
- **Short:** **5.0**, split into not booked **0.0** + booked but not delivered **5.0**.
- **May clear:** completed and not-recorded time, counted once, is 3 + 2 + 3 = 8.0 ≥ 8.0, so **yes**.

**CL05, W2**
- **Same slot twice:** the Mon 09–12 slot is booked twice and counted once, so scheduled = **9.0**.
- **Delivered:** **9.0** (64%), so behind.
- **May clear:** the not-recorded session is the same time as a completed one, so the total stays 9.0 < 11.2, and the answer is **no**.

### `client_weeks`

| client | wk | auth | sched | deliv | not rec | short | deliv % | not booked | booked not deliv | booked over | behind | may clear | wks behind |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| CL01 | W1 | 12.0 | 11.5 | 9.5 | 0.0 | 2.5 | 79% | 0.5 | 2.0 | 0.0 | yes | no | 2 of 2 |
| CL02 | W1 | 10.0 | 8.0 | 8.0 | 0.0 | 2.0 | 80% | 2.0 | 0.0 | 0.0 | no | – | 0 of 2 |
| CL03 | W1 | 8.0 | 0.0 | 0.0 | 0.0 | 8.0 | 0% | 8.0 | 0.0 | 0.0 | yes | no | 2 of 2 |
| CL04 | W1 | 10.0 | 8.0 | 6.0 | 0.0 | 4.0 | 60% | 2.0 | 2.0 | 0.0 | yes | no | 2 of 2 |
| CL01 | W2 | 14.0 | 12.0 | 10.0 | 0.0 | 4.0 | 71% | 2.0 | 2.0 | 0.0 | yes | no | 2 of 2 |
| CL02 | W2 | 10.0 | 10.0 | 10.0 | 0.0 | 0.0 | 100% | 0.0 | 0.0 | 0.0 | no | – | 0 of 2 |
| CL03 | W2 | 8.0 | 0.0 | 0.0 | 0.0 | 8.0 | 0% | 8.0 | 0.0 | 0.0 | yes | no | 2 of 2 |
| CL04 | W2 | 10.0 | 12.0 | 5.0 | 3.0 | 5.0 | 50% | 0.0 | 5.0 | 2.0 | yes | yes | 2 of 2 |
| CL05 | W2 | 14.0 | 9.0 | 9.0 | 3.0 | 5.0 | 64% | 5.0 | 0.0 | 0.0 | yes | no | 1 of 2 |

CL05 has no W1 row, because it had no authorization that week.

### `center_weeks` (each figure is the sum of the center's clients; % and behind come from those totals)

| center | wk | auth | sched | deliv | not rec | short | deliv % | not booked | booked not deliv | booked over | clients behind | behind | wks behind |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Alder | W1 | 22.0 | 19.5 | 17.5 | 0.0 | 4.5 | 79% | 2.5 | 2.0 | 0.0 | 1 | yes | 1 of 2 |
| Birch | W1 | 18.0 | 8.0 | 6.0 | 0.0 | 12.0 | 33% | 10.0 | 2.0 | 0.0 | 2 | yes | 2 of 2 |
| Alder | W2 | 24.0 | 22.0 | 20.0 | 0.0 | 4.0 | 83% | 2.0 | 2.0 | 0.0 | 1 | no | 1 of 2 |
| Birch | W2 | 32.0 | 21.0 | 14.0 | 6.0 | 18.0 | 43% | 13.0 | 5.0 | 2.0 | 3 | yes | 2 of 2 |

**Ranking, W2** (most hours short first; ties go to the lower delivered %, then the ID):
- **Centers:** Birch.
- **Clients:**
  1. CL03 (8.0)
  2. CL04 (5.0, 50%)
  3. CL05 (5.0, 64%)
  4. CL01 (4.0)

---

## 4. Report (`out/report.html`)

Built from the tables only. Last week = W2.

**① Note slot.** See §5.5.

**② Region filter.** All regions · North · South. Picking a region hides the other region's rows in ④–⑥, and no number changes:
- **North** (Alder, CL01, CL02): ④ None in this region. ⑤ CL01 (Alder). ⑥ Alder.
- **South** (Birch, CL03, CL04, CL05): ④ Birch. ⑤ CL03, CL04, CL05. ⑥ Birch.

**③ Rule.** A center or client is behind when it delivered less than 80% of its authorized hours that week.

**④ Centers behind, week of 9 Nov 2026**

| center | auth | sched | deliv | deliv % | short | not booked | booked not deliv | not recorded | weeks behind | markers |
|---|---|---|---|---|---|---|---|---|---|---|
| Birch | 32.0 | 21.0 | 14.0 | 43% | 18.0 | 13.0 | 5.0 | 6.0 | 2 of 2 | booked 2.0 h over authorized |

**⑤ Clients behind, week of 9 Nov 2026**

| client | auth | sched | deliv | deliv % | short | not booked | booked not deliv | not recorded | weeks behind | markers |
|---|---|---|---|---|---|---|---|---|---|---|
| CL03 (Birch) | 8.0 | 0.0 | 0.0 | 0% | 8.0 | 8.0 | 0.0 | 0.0 | 2 of 2 | no sessions |
| CL04 (Birch) | 10.0 | 12.0 | 5.0 | 50% | 5.0 | 0.0 | 5.0 | 3.0 | 2 of 2 | may clear · booked 2.0 h over authorized |
| CL05 (Birch) | 14.0 | 9.0 | 9.0 | 64% | 5.0 | 5.0 | 0.0 | 3.0 | 1 of 2 | |
| CL01 (Alder) | 14.0 | 12.0 | 10.0 | 71% | 4.0 | 2.0 | 2.0 | 0.0 | 2 of 2 | |

**⑥ All centers, all weeks**

| center | week | auth | sched | deliv | deliv % | behind |
|---|---|---|---|---|---|---|
| Alder | 2 Nov | 22.0 | 19.5 | 17.5 | 79% | ● |
| Alder | 9 Nov | 24.0 | 22.0 | 20.0 | 83% | |
| Birch | 2 Nov | 18.0 | 8.0 | 6.0 | 33% | ● |
| Birch | 9 Nov | 32.0 | 21.0 | 14.0 | 43% | ● |

**⑦ Data quality**
- **Rows:** 39 read = 29 used + 10 set aside:
  - exact copy 1
  - older record 1
  - conflicting records 2
  - client not on roster 1
  - no authorization that week 1
  - implausible duration 2
  - unknown status 1
  - unreadable timestamp 1
- **Fixes:** status spelling 8 · seconds 1 · blank center 1 · center differs 1
- **Flags:**
  - not recorded: 2 sessions (6.0 h)
  - overlaps: 2 pairs, counted once
  - booked over authorized: CL04, 9 Nov, 2.0 h
- ▸ Set-aside rows, each with its reason (collapsed)

---

## 5. Note

### 5.1 What Claude receives: the cards (written by code from the W2 tables)

```
overall       "week of 9 Nov 2026" | "1 of 2 centers behind" | "4 of 5 clients behind" | "only Alder on track"
              "2 sessions (6.0 h) with no recorded outcome" | "1 flagged client may clear"
Birch         "43% delivered" | "18.0 h short" | "2 of 2 weeks behind" | "13.0 h not booked"
              "5.0 h booked but not delivered" | "most of the gap not booked" | "3 clients behind"
              "6.0 h with no recorded outcome"
CL03 (Birch)  "0% delivered" | "8.0 h short" | "no sessions in 2 weeks"
CL04 (Birch)  "50% delivered" | "5.0 h short" | "may clear once outcomes are recorded"
CL05 (Birch)  "64% delivered" | "5.0 h short"
CL01 (Alder)  "71% delivered" | "4.0 h short"
```

**With the cards, Claude gets these rules:**
- copy phrases exactly,
- name centers and clients exactly as on the card,
- one center or client per sentence,
- most urgent first,
- no causes, advice, judgements or comparisons,
- 1–6 bullets, 150 words at most.

**Claude never sees:** raw rows, the tables, W1, or CL02 (on track, so it has no card).

**Code keeps, for checking:** who owns each phrase, every name in the data, and who is most urgent (Birch).

### 5.2 What Claude writes

```
1. Week of 9 Nov 2026: 1 of 2 centers behind, 4 of 5 clients behind; only Alder on track.
2. Birch: 43% delivered, 18.0 h short, 2 of 2 weeks behind; most of the gap not booked
   (13.0 h not booked, 5.0 h booked but not delivered).
3. CL03 (Birch): no sessions in 2 weeks, 8.0 h short.
4. CL04 (Birch): 50% delivered, 5.0 h short; may clear once outcomes are recorded.
5. CL05 (Birch): 64% delivered, 5.0 h short. CL01 (Alder): 71% delivered, 4.0 h short.
6. Open: 2 sessions (6.0 h) with no recorded outcome; 1 flagged client may clear.
```

### 5.3 How the checker verifies it

For each sentence, the checker ticks off every card name and every card phrase, then asks:
- whose card holds that exact text?
- is anything with a number left unticked?

The reply itself is never changed.

| sentence | names ticked | phrases ticked → card holding that exact text | left unticked |
|---|---|---|---|
| 1 | none | 4 phrases → overall | nothing ✓ |
| 2 | Birch | 6 phrases → Birch | nothing ✓ |
| 3 | CL03 (Birch) | "no sessions in 2 weeks", "8.0 h short" → CL03 | nothing ✓ |
| 4 | CL04 (Birch) | 3 phrases → CL04 | nothing ✓ |
| 5a | CL05 (Birch) | "64% delivered", "5.0 h short" → CL05 | nothing ✓ |
| 5b | CL01 (Alder) | "71% delivered", "4.0 h short" → CL01 | nothing ✓ |
| 6 | none | 2 phrases → overall | nothing ✓ |

The first name is Birch, the most urgent one ✓. 97 words ✓. **The note passes and is shown exactly as written.**

### 5.4 Mistakes that are caught

| Claude writes | what's wrong | caught by |
|---|---|---|
| "Birch: 19.0 h short." | no card has "19.0 h short" (invented) | a: number left unticked |
| "CL05 (Birch): 8.0 h short." | "8.0 h short" is on CL03's card | b: belongs to someone else |
| "Birch: 5.0 h short." | that phrase is on CL04's and CL05's cards | b |
| "Its gap: 13.0 h not booked." | no name next to the number | b |
| "Alder is also behind." | Alder has no card, so it isn't behind | c |
| "CL05 (Alder): 64% delivered." | wrong center, so it's not CL05's card name and "05" is left | a |
| a note that starts with CL03 | Birch is more urgent | d |
| a note that names no one | doesn't say where to look first | d |
| "Birch is short because two staff were out." | a cause, and a number word | a |
| "ALDER is behind." | Alder is on track; names count in any capitals | c |
| plain text instead of JSON · 7 bullets | wrong shape | 0 |
| 170 words | too long | f |

Not caught, by design: wording with no number, such as "Birch is doing fine." (PLAN.md §8, limit).

### 5.5 What goes into the report's slot ①

| outcome | slot ① shows |
|---|---|
| passes (first try or after one retry) | the note, labelled **"AI draft · 18 numbers checked ✓"** |
| fails twice · API error · refusal | banner "AI note failed checks: <reason>"; the draft is never shown |
| no Claude credentials | banner "AI note not run" |

Sections ②–⑦ are the same in every case. Every run is recorded in `out/note_log.json`: the cards, each reply, and each check result.

---

## 6. The same note step at real size (real data, week of 11-09)

The cards are built from the real data (15 cards, 61 phrases). The note is an example of a correct reply; the real Claude call is made in Stage 6.

```
1. Week of 9 Nov 2026: 4 of 5 centers behind, 37 of 60 clients behind; only Northside on track.
2. Lakeview: 49% delivered, 121.0 h short, 6 of 6 weeks behind; about half of the gap not booked
   (62.5 h not booked, 58.5 h booked but not delivered).
3. Valley: 91.0 h short, most of the gap not booked (71.0 h not booked). Eastgate: 86.5 h short. Harbor: 59.0 h short.
4. CL0043 (Valley) and CL0058 (Lakeview): no sessions in 6 weeks, 30.0 h short.
5. CL0019 (Eastgate): 46% delivered, 16.0 h short.
6. Open: 18 sessions (43.0 h) with no recorded outcome; 6 flagged clients may clear.
```

**Claude's job at this size:**
- **Picks** 21 of the 61 phrases: Lakeview in full, Valley's main cause, only the hours short for Eastgate and Harbor, and the top 3 clients.
- **Groups** the two clients whose facts are identical into one line. That passes the checks, because both cards hold both phrases.
- **Orders** the note by urgency, keeps it within 102 words, and writes the connecting words.

The checker runs the same way as in §5.3.
