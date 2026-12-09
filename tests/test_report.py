import re
from dataclasses import replace
from datetime import date, datetime
from fractions import Fraction
from html import unescape

from session_report.__main__ import main
from session_report.clean import Cleaned, Session, clean
from session_report.load import Authorization, Export, load
from session_report.report import NoteOutcome, hours, percent, render
from session_report.tables import build_tables
from tests.data import SAMPLE_EXPORT


# §5: a row that's behind never shows "80%", and fractions print as hours
def test_rounds_percentages_down_so_a_row_that_is_behind_never_shows_80_percent():
    assert percent(Fraction(7999, 10000)) == "79%"
    assert percent(Fraction(19, 24)) == "79%"
    assert percent(Fraction(4, 5)) == "80%"
    assert percent(Fraction(5, 6)) == "83%"


def test_shows_hours_to_one_decimal_never_as_a_fraction():
    assert hours(Fraction(190, 7)) == "27.1"
    assert hours(Fraction(12)) == "12.0"
    assert hours(Fraction(9, 4)) == "2.3"
    assert hours(Fraction(0)) == "0.0"


# S2: hand-worked answers on a small made-up dataset match exactly
# WALKTHROUGH.md §3: auth, sched, deliv, not rec, short, deliv %, not booked, booked not deliv, booked over,
# then behind, may clear (clients) or clients behind (centers), and weeks behind.
HAND_WORKED_CLIENT_WEEKS = {
    ("CL01", "2026-11-02"): ("12.0", "11.5", "9.5", "0.0", "2.5", "79%", "0.5", "2.0", "0.0", True, False, 2),
    ("CL02", "2026-11-02"): ("10.0", "8.0", "8.0", "0.0", "2.0", "80%", "2.0", "0.0", "0.0", False, False, 0),
    ("CL03", "2026-11-02"): ("8.0", "0.0", "0.0", "0.0", "8.0", "0%", "8.0", "0.0", "0.0", True, False, 2),
    ("CL04", "2026-11-02"): ("10.0", "8.0", "6.0", "0.0", "4.0", "60%", "2.0", "2.0", "0.0", True, False, 2),
    ("CL01", "2026-11-09"): ("14.0", "12.0", "10.0", "0.0", "4.0", "71%", "2.0", "2.0", "0.0", True, False, 2),
    ("CL02", "2026-11-09"): ("10.0", "10.0", "10.0", "0.0", "0.0", "100%", "0.0", "0.0", "0.0", False, False, 0),
    ("CL03", "2026-11-09"): ("8.0", "0.0", "0.0", "0.0", "8.0", "0%", "8.0", "0.0", "0.0", True, False, 2),
    ("CL04", "2026-11-09"): ("10.0", "12.0", "5.0", "3.0", "5.0", "50%", "0.0", "5.0", "2.0", True, True, 2),
    ("CL05", "2026-11-09"): ("14.0", "9.0", "9.0", "3.0", "5.0", "64%", "5.0", "0.0", "0.0", True, False, 1),
}
HAND_WORKED_CENTER_WEEKS = {
    ("C1", "2026-11-02"): ("22.0", "19.5", "17.5", "0.0", "4.5", "79%", "2.5", "2.0", "0.0", True, 1, 1),
    ("C2", "2026-11-02"): ("18.0", "8.0", "6.0", "0.0", "12.0", "33%", "10.0", "2.0", "0.0", True, 2, 2),
    ("C1", "2026-11-09"): ("24.0", "22.0", "20.0", "0.0", "4.0", "83%", "2.0", "2.0", "0.0", False, 1, 1),
    ("C2", "2026-11-09"): ("32.0", "21.0", "14.0", "6.0", "18.0", "43%", "13.0", "5.0", "2.0", True, 3, 2),
}


def shown(figures):
    return (
        hours(figures.authorized_h), hours(figures.scheduled_h), hours(figures.delivered_h),
        hours(figures.not_recorded_h), hours(figures.short_h), percent(figures.delivered_pct),
        hours(figures.not_booked_h), hours(figures.booked_not_delivered_h), hours(figures.over_booked_h),
        figures.behind,
    )


def test_turns_the_hand_worked_export_into_exactly_its_hand_worked_tables():
    export = load(SAMPLE_EXPORT)
    tables = build_tables(export, clean(export))
    client_weeks = {
        (row.client_id, str(row.week)): shown(row.figures) + (row.may_clear, row.weeks_behind)
        for row in tables.client_weeks
    }
    center_weeks = {
        (row.center_id, str(row.week)): shown(row.figures) + (row.clients_behind, row.weeks_behind)
        for row in tables.center_weeks
    }
    assert client_weeks == HAND_WORKED_CLIENT_WEEKS
    assert center_weeks == HAND_WORKED_CENTER_WEEKS


def test_writes_report_html_with_all_six_sections_with_a_note_or_a_banner_in_the_slot(tmp_path):  # smoke
    main(["--data", str(SAMPLE_EXPORT), "--out", str(tmp_path)])
    page = (tmp_path / "report.html").read_text(encoding="utf-8")
    for section_id in ("note", "rule", "centers-behind", "clients-behind", "all-centers", "data-quality"):
        assert f"<section id='{section_id}'>" in page
    assert "AI note not run" in page

    export = load(SAMPLE_EXPORT)
    cleaned = clean(export)
    note = NoteOutcome(bullets=("Birch: 18.0 h short.",), numbers_checked=1)
    page = render(export, cleaned, build_tables(export, cleaned), note)
    assert "AI draft · 1 numbers checked ✓" in page
    assert "<li>Birch: 18.0 h short.</li>" in page


# S3 and §6: every number sits under the week it's for, so a count over all weeks isn't read as one week's
def test_shows_the_clients_behind_and_every_center_week_by_week_with_the_delivered_pct_of_each_week_shaded_when_behind():
    export = Export(
        center_names={"C1": "Alder", "C2": "Birch"},
        home_centers={"CL01": "C1", "CL02": "C2"},
        authorizations=(
            Authorization("CL01", Fraction(8), date(2026, 10, 1), date(2027, 3, 31)),
            Authorization("CL02", Fraction(8), date(2026, 11, 9), date(2027, 3, 31)),  # none in the week of 2 Nov
        ),
        sessions=(),
        center_regions={"C1": "North", "C2": "South"},
    )
    sessions = (  # CL01 delivers 8 of 8 h in the week of 2 Nov, then 0 of 8 h; CL02 books nothing
        Session("S1", "CL01", "C1", date(2026, 11, 2), datetime(2026, 11, 2, 9), datetime(2026, 11, 2, 17), 480,
                "completed"),
        Session("S2", "CL01", "C1", date(2026, 11, 9), datetime(2026, 11, 9, 9), datetime(2026, 11, 9, 17), 480,
                "cancelled"),
    )
    cleaned = Cleaned(sessions, ledger=(), export_time=datetime(2026, 11, 16))
    page = render(export, cleaned, build_tables(export, cleaned), NoteOutcome(banner="AI note not run"))

    assert "This export covers 2 weeks: 2 Nov 2026 – 9 Nov 2026. A week runs Monday to Sunday" in page
    assert "Shaded: behind. –: no hours authorized that week." in page
    assert "<h2>Centers behind in the week of 9 Nov 2026</h2>" in page
    assert "<h2>Clients behind in the week of 9 Nov 2026</h2>" in page
    figures = ["authorized", "scheduled", "delivered", "delivered %", "hours short",
               "not booked", "booked but not delivered", "not recorded"]
    assert tables_in(page, "centers-behind") == [[  # the week of 9 Nov only: Alder delivered 8.0 h the week before
        ["center", *figures, "markers"],
        ["Alder", "8.0", "8.0", "0.0", "0%", "8.0", "0.0", "8.0", "0.0", ""],
        ["Birch", "8.0", "0.0", "0.0", "0%", "8.0", "8.0", "0.0", "0.0", ""],
    ]]
    assert tables_in(page, "clients-behind") == [
        [
            ["client", *figures, "markers"],
            ["CL01 (Alder)", "8.0", "8.0", "0.0", "0%", "8.0", "0.0", "8.0", "0.0", ""],
            ["CL02 (Birch)", "8.0", "0.0", "0.0", "0%", "8.0", "8.0", "0.0", "0.0", "no sessions"],
        ],
        [
            ["client", "2 Nov", "9 Nov", "weeks behind"],
            ["CL01 (Alder)", "100%", "0% shaded", "1 of 2"],
            ["CL02 (Birch)", "–", "0% shaded", "1 of 2"],
        ],
    ]
    assert tables_in(page, "all-centers") == [
        [
            ["center", "2 Nov", "9 Nov", "weeks behind"],
            ["Alder", "100%", "0% shaded", "1 of 2"],
            ["Birch", "–", "0% shaded", "1 of 2"],
        ],
        [
            ["center", "week", "authorized", "scheduled", "delivered"],
            ["Alder", "2 Nov 2026", "8.0", "8.0", "8.0"],
            ["Alder", "9 Nov 2026", "8.0", "8.0", "0.0"],
            ["Birch", "2 Nov 2026", "0.0", "0.0", "0.0"],
            ["Birch", "9 Nov 2026", "8.0", "0.0", "0.0"],
        ],
    ]


# S2: the director can see what's wrong in the export and whether it changes the numbers
def test_sorts_data_problems_into_not_counted_worth_a_look_and_corrected_each_with_its_count():
    # WALKTHROUGH.md §2. Row numbers there are file lines minus the header line.
    export = load(SAMPLE_EXPORT)
    cleaned = clean(export)
    page = render(export, cleaned, build_tables(export, cleaned), NoteOutcome(banner="AI note not run"))
    quality = section_of(page, "data-quality")

    assert ("The export has 39 rows. 29 sessions are counted. Of the other 10 rows, "
            "2 repeat a session already counted and 8 can't be counted.") in unescape(quality)
    assert re.findall(r"<h3>(.*?)</h3>", quality) == [
        "Not counted: missing from every hour figure", "Counted, but worth a look",
        "Corrected: no effect on the numbers",
    ]
    not_counted, worth_a_look, corrected, rows_not_counted = tables_in(page, "data-quality")
    assert dict(not_counted[1:]) == {
        "Client not in the client list": "1",  # row 33
        "Client has no authorized hours that week": "1",  # row 14
        "Status that isn't completed, cancelled, no-show or scheduled, in any spelling": "1",  # row 36
        "Session length that isn't 15 minutes to 8 hours": "2",  # rows 34, 35
        "Date or time that can't be read": "1",  # row 37
        "Two versions of a session, updated at the same time, that disagree": "2",  # rows 38, 39
    }
    assert worth_a_look == [
        ["issue", "how many", "effect on the report"],
        [  # rows 28 and 30, 3 h each; CL04 could reach 8.0 of 10 h
            'No outcome recorded: still "scheduled" after the session started', "2 (6.0 h)",
            'Counted as not delivered. Once recorded, 1 client behind in the week of 9 Nov 2026 could reach 80% '
            '(marked "may clear").',
        ],
        [  # rows 2 + 3 overlap by 1 h, both completed; rows 29 + 30 overlap, but row 30 isn't delivered
            "Same client booked at overlapping times", "2 pairs",
            "The overlapping time counts once. Counting it twice would add 1.0 h to delivered hours.",
        ],
        [
            "Client booked for more hours than authorized", "1 client-week",
            "CL04 (Birch), week of 9 Nov 2026: 2.0 h over.",
        ],
    ]
    assert dict(corrected[1:]) == {
        "Same session listed more than once": "2",  # rows 8, 12
        "Status typed a non-standard way, such as COMPLETE or No-Show": "8",  # rows 1, 3, 9, 10, 13, 24, 25, 27
        "Session length recorded in seconds instead of minutes": "1",  # row 6
        "No center on the session": "1",  # row 10
        "Center on the session isn't the client's home center": "1",  # row 9
    }
    assert sorted(int(row[0]) for row in rows_not_counted[1:]) == [9, 13, 15, 34, 35, 36, 37, 38, 39, 40]


# §7 and S7: the director picks a region right under the note
def test_puts_the_region_filter_right_under_the_note_with_all_regions_then_each_region_a_to_z():
    export = load(SAMPLE_EXPORT)  # C1 Alder is North, C2 Birch is South
    page = page_for(export)
    assert re.findall(r"<section id='(.*?)'>", page)[:3] == ["note", "region", "rule"]
    assert options_in(page) == ["All regions", "North", "South"]
    assert options_in(page_for(replace(export, center_regions={"C1": "South", "C2": "North"}))) == [
        "All regions", "North", "South",
    ]
    assert options_in(page_for(replace(export, center_regions={"C1": "North", "C2": "North"}))) == [
        "All regions", "North",
    ]


# S7: a region shows only its own centers and clients, with numbers unchanged
def test_tags_each_row_in_the_lists_of_who_is_behind_and_all_centers_with_its_home_center_region_and_no_other_row():
    # WALKTHROUGH.md §4 ②: Alder, CL01 and CL02 are North; Birch, CL03, CL04 and CL05 are South.
    page = page_for(load(SAMPLE_EXPORT))
    assert regions_in(page, "centers-behind") == [[None, "South"]]  # Birch
    assert regions_in(page, "clients-behind") == [
        [None, "South", "South", "South", "North"],  # CL03, CL04, CL05, CL01
        [None, "South", "South", "South", "North"],  # the same clients, week by week
    ]
    assert regions_in(page, "all-centers") == [
        [None, "North", "South"],  # Alder, Birch
        [None, "North", "North", "South", "South"],  # Alder ×2 weeks, Birch ×2 weeks
    ]
    for section_id in ("note", "region", "rule", "data-quality"):
        assert "data-region" not in section_of(page, section_id)


def page_for(export):
    cleaned = clean(export)
    return render(export, cleaned, build_tables(export, cleaned), NoteOutcome(banner="AI note not run"))


def options_in(page):
    return re.findall(r"<option[^>]*>(.*?)</option>", section_of(page, "region"))


def regions_in(page, section_id):
    """Each table in a section as the region tag of each row, header row first; None for a row with no tag."""
    return [
        [next(iter(re.findall(r"data-region='(.*?)'", attributes)), None)
         for attributes in re.findall(r"<tr([^>]*)>", table)]
        for table in re.findall(r"<table>(.*?)</table>", section_of(page, section_id))
    ]


def section_of(page, section_id):
    return re.search(rf"<section id='{section_id}'>(.*?)</section>", page).group(1)


def tables_in(page, section_id):
    """Each table in a section as rows of cell text, header row first, with " shaded" after a shaded cell."""
    return [
        [
            [unescape(text) + (" shaded" if shaded else "")
             for shaded, text in re.findall(r"<t[hd]( class='behind')?>(.*?)</t[hd]>", row)]
            for row in re.findall(r"<tr[^>]*>(.*?)</tr>", table)
        ]
        for table in re.findall(r"<table>(.*?)</table>", section_of(page, section_id))
    ]
