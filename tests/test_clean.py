from collections import Counter
from datetime import date, datetime
from fractions import Fraction

import pytest

from session_report.clean import clean, read_status
from session_report.load import Authorization, Export, ExportError, RawRow, load
from tests.data import SAMPLE_EXPORT


@pytest.fixture(scope="module")
def export():
    return load(SAMPLE_EXPORT)


@pytest.fixture(scope="module")
def sample(export):
    return clean(export)


def row(session_id, start="2026-11-09 09:00", duration="120", status="completed",
        last_updated="2026-11-09 18:00", client_id="CL01", center_id="C1"):
    return {
        "session_id": session_id, "client_id": client_id, "therapist_id": "T1", "center_id": center_id,
        "scheduled_start": start, "duration": duration, "status": status, "last_updated": last_updated,
    }


def clean_made_up(*rows):
    return clean(Export(
        center_names={"C1": "Alder", "C2": "Birch"},
        home_centers={"CL01": "C1", "CL02": "C2"},
        authorizations=(
            Authorization("CL01", Fraction(10), date(2026, 10, 1), date(2027, 3, 31)),
            Authorization("CL02", Fraction(10), date(2026, 11, 11), date(2027, 3, 31)),  # starts Wed 11 Nov
        ),
        sessions=tuple(RawRow(line, values) for line, values in enumerate(rows, start=2)),
        center_regions={"C1": "North", "C2": "South"},
    ))


def used(cleaned, session_id):
    return [session for session in cleaned.sessions if session.session_id == session_id]


def ledger_of(cleaned, session_id):
    return sorted(
        (entry.raw_row.line, entry.kind, entry.reason)
        for entry in cleaned.ledger if entry.session_id == session_id
    )


# P1: matching only "completed" finds about half the completed rows
SPELLINGS = {
    "completed": "completed", "Completed": "completed", "COMPLETE": "completed",
    "canceled": "cancelled", "Cancelled": "cancelled", "cancelled": "cancelled",
    "No-Show": "no_show", "noshow": "no_show", "no_show": "no_show",
    "scheduled": "scheduled",
}


def test_maps_every_status_spelling_in_the_export_counting_a_fix_when_the_spelling_changes():
    assert {spelling: read_status(spelling) for spelling in SPELLINGS} == SPELLINGS
    cleaned = clean_made_up(*(row(f"S{i}", status=spelling) for i, spelling in enumerate(SPELLINGS)))
    respelled = {entry.raw_row.values["status"] for entry in cleaned.ledger if entry.reason == "status spelling"}
    assert respelled == {"Completed", "COMPLETE", "canceled", "Cancelled", "No-Show", "noshow"}


def test_sets_aside_an_unknown_status(sample):
    assert used(sample, "S34") == []
    assert ledger_of(sample, "S34") == [(37, "set aside", "unknown status")]


# P2: read as minutes, Harbor's seconds would show 40,074 h instead of about 1,276 h
def test_keeps_durations_from_15_to_480_as_minutes():
    cleaned = clean_made_up(row("S1", duration="15"), row("S2", duration="480", start="2026-11-10 09:00"))
    assert [session.minutes for session in cleaned.sessions] == [15, 480]
    assert used(cleaned, "S1")[0].end == datetime(2026, 11, 9, 9, 15)
    assert cleaned.ledger == ()


def test_converts_durations_given_in_seconds_to_minutes_counting_a_fix(sample):
    assert used(sample, "S06")[0].minutes == 180
    assert ledger_of(sample, "S06") == [(7, "fixed", "seconds")]


def test_sets_aside_a_duration_that_is_neither_15_to_480_minutes_nor_the_same_in_seconds(sample):
    assert ledger_of(sample, "S32") == [(35, "set aside", "implausible duration")]
    assert ledger_of(sample, "S33") == [(36, "set aside", "implausible duration")]


# §3: never guess silently
def test_sets_aside_a_session_whose_start_does_not_parse(sample):
    assert ledger_of(sample, "S35") == [(38, "set aside", "unreadable timestamp")]


def test_sets_aside_a_session_whose_last_updated_time_does_not_parse():
    cleaned = clean_made_up(row("S1"), row("S2", last_updated="9 Nov"))
    assert used(cleaned, "S2") == []
    assert ledger_of(cleaned, "S2") == [(3, "set aside", "unreadable timestamp")]


# P3: 142 IDs appear twice, and counting both would double their hours
def test_keeps_one_of_two_identical_rows_and_sets_the_other_aside_as_an_exact_copy(sample):
    assert len(used(sample, "S07")) == 1
    assert ledger_of(sample, "S07") == [(9, "set aside", "exact copy")]


def test_keeps_the_newest_record_of_a_session_and_sets_older_ones_aside(sample):
    assert used(sample, "S11")[0].status == "completed"
    assert ledger_of(sample, "S11") == [(13, "set aside", "older record"), (14, "fixed", "status spelling")]


def test_sets_aside_both_records_when_they_share_an_update_time_but_differ(sample):
    assert used(sample, "S36") == []
    assert ledger_of(sample, "S36") == [(39, "set aside", "conflicting records"), (40, "set aside", "conflicting records")]


def test_sets_aside_the_whole_session_when_its_newest_record_is_unreadable_instead_of_using_an_older_one():
    cleaned = clean_made_up(
        row("S1", status="scheduled", last_updated="2026-11-06 10:00"),
        row("S1", status="attended", last_updated="2026-11-09 18:00"),
    )
    assert used(cleaned, "S1") == []
    assert ledger_of(cleaned, "S1") == [(2, "set aside", "older record"), (3, "set aside", "unknown status")]


def test_treats_an_unreadable_last_updated_time_as_the_newest_record_instead_of_using_an_older_one():
    cleaned = clean_made_up(
        row("S1", status="scheduled", last_updated="2026-11-06 10:00"),
        row("S1", status="completed", last_updated="later"),
    )
    assert used(cleaned, "S1") == []
    assert ledger_of(cleaned, "S1") == [(2, "set aside", "older record"), (3, "set aside", "unreadable timestamp")]


# P4: 18 real sessions (43.0 h) are still "scheduled" after their start; neither delivered nor missing
def test_takes_the_export_time_as_the_latest_last_updated_time(sample):
    assert sample.export_time == datetime(2026, 11, 15, 9, 0)


def test_stops_when_no_last_updated_time_parses_because_the_export_time_is_unknown():
    with pytest.raises(ExportError, match="sessions.csv: no readable last_updated"):
        clean_made_up(row("S1", last_updated="soon"))


def test_marks_a_scheduled_session_not_recorded_when_it_started_before_the_export_time(sample):
    assert used(sample, "S26")[0].status == "not_recorded"
    assert ledger_of(sample, "S26") == [(29, "flagged", "not recorded")]


def test_marks_a_scheduled_session_upcoming_when_it_starts_after_the_export_time():
    cleaned = clean_made_up(
        row("S1", last_updated="2026-11-09 18:00"),
        row("S2", start="2026-11-10 09:00", status="scheduled", last_updated="2026-11-06 10:00"),
    )
    assert used(cleaned, "S2")[0].status == "upcoming"
    assert ledger_of(cleaned, "S2") == []


# Interpretation 1: every weekly total depends on weeks running Monday to Sunday
def test_puts_each_session_in_the_monday_to_sunday_week_of_its_start():
    cleaned = clean_made_up(row("S1", start="2026-11-15 23:00"), row("S2", start="2026-11-16 00:00"))
    assert used(cleaned, "S1")[0].week == date(2026, 11, 9)
    assert used(cleaned, "S2")[0].week == date(2026, 11, 16)


# P6: these sessions have no authorized hours to count against
def test_sets_aside_a_session_for_a_client_who_is_not_on_the_roster(sample):
    assert ledger_of(sample, "S31") == [(34, "set aside", "client not on roster")]


def test_sets_aside_a_session_in_a_week_with_no_authorization_for_its_client(sample):
    assert ledger_of(sample, "S12") == [(15, "set aside", "no authorization that week")]


def test_keeps_a_session_in_a_week_that_has_an_authorization_even_on_a_day_before_it_starts():
    cleaned = clean_made_up(row("S1", client_id="CL02", center_id="C2", start="2026-11-09 09:00"))
    assert used(cleaned, "S1")[0].week == date(2026, 11, 9)


# P7: 14 real sessions have a blank center
def test_assigns_a_session_with_a_blank_center_to_its_client_home_center_counting_a_fix(sample):
    assert used(sample, "S09")[0].center_id == "C2"
    assert ledger_of(sample, "S09") == [(11, "fixed", "blank center"), (11, "fixed", "status spelling")]


def test_assigns_a_session_whose_center_disagrees_to_its_client_home_center_counting_a_fix(sample):
    assert used(sample, "S08")[0].center_id == "C1"
    assert ledger_of(sample, "S08") == [(10, "fixed", "center differs"), (10, "fixed", "status spelling")]


# S2: rows read = rows used + rows set aside, with a count for each reason
def test_balances_rows_read_against_rows_used_plus_rows_set_aside_with_a_count_for_each_reason(export, sample):
    set_aside = Counter(entry.reason for entry in sample.ledger if entry.kind == "set aside")
    assert set_aside == {
        "exact copy": 1, "older record": 1, "conflicting records": 2, "client not on roster": 1,
        "no authorization that week": 1, "implausible duration": 2, "unknown status": 1, "unreadable timestamp": 1,
    }
    assert len(export.sessions) == 39
    assert len(sample.sessions) == 29
    assert len(export.sessions) == len(sample.sessions) + sum(set_aside.values())
