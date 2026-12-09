from datetime import date, datetime, timedelta
from fractions import Fraction

import pytest

from session_report.clean import Cleaned, Session, clean, week_of
from session_report.load import Authorization, Export, load
from session_report.tables import build_tables, with_weeks_behind_and_rank
from tests.data import SAMPLE_EXPORT

W1, W2 = date(2026, 11, 2), date(2026, 11, 9)
HOME_CENTERS = {"CL01": "C1", "CL02": "C1"}


@pytest.fixture(scope="module")
def sample():
    export = load(SAMPLE_EXPORT)
    return build_tables(export, clean(export))


def client(tables, client_id, week):
    return next((row for row in tables.client_weeks if row.client_id == client_id and row.week == week), None)


def center(tables, center_id, week):
    return next(row for row in tables.center_weeks if row.center_id == center_id and row.week == week)


def session(client_id, start, minutes, status="completed"):
    return Session(
        f"{client_id} {start}", client_id, HOME_CENTERS[client_id], week_of(start),
        start, start + timedelta(minutes=minutes), minutes, status,
    )


def tables_for(sessions, authorizations, center_names={"C1": "Alder"}):
    export = Export(center_names, HOME_CENTERS, tuple(authorizations), sessions=(),
                    center_regions={center_id: "North" for center_id in center_names})
    return build_tables(export, Cleaned(tuple(sessions), (), datetime(2026, 11, 30)))


def authorization(client_id, hours_per_week):
    return Authorization(client_id, Fraction(hours_per_week), date(2026, 10, 1), date(2027, 3, 31))


def week_of_9_nov(client_id, *minutes_per_day):
    """One completed 09:00 session per day from Monday 9 Nov."""
    return [session(client_id, datetime(2026, 11, 9 + day, 9), minutes) for day, minutes in enumerate(minutes_per_day)]


# S1 and P5: every week appears, and three real clients have authorizations but no sessions
def test_includes_every_week_from_the_first_session_to_the_last_even_a_week_with_no_sessions():
    sessions = [session("CL01", datetime(2026, 11, 2, 9), 120), session("CL01", datetime(2026, 11, 16, 9), 120)]
    tables = tables_for(sessions, [authorization("CL01", 10)])
    assert tables.weeks == (date(2026, 11, 2), date(2026, 11, 9), date(2026, 11, 16))


def test_gives_an_authorized_client_with_no_sessions_a_row_each_week_with_zero_scheduled_and_delivered(sample):
    for week in (W1, W2):
        figures = client(sample, "CL03", week).figures
        assert (figures.authorized_h, figures.scheduled_h, figures.delivered_h) == (8, 0, 0)


def test_gives_a_client_no_row_in_a_week_without_an_authorization(sample):
    assert client(sample, "CL05", W1) is None


def test_builds_rows_only_for_the_report_weeks_even_when_authorizations_run_longer(sample):
    assert sample.weeks == (W1, W2)
    assert {row.week for row in sample.client_weeks} == {W1, W2}
    assert len(sample.client_weeks) == 9


# P8: seven real authorizations change partway through a week
def test_prorates_authorized_hours_by_day_when_the_weekly_rate_changes_midweek(sample):
    assert client(sample, "CL01", W1).figures.authorized_h == 12


# P9: counting overlaps twice adds 422 h (7.4%)
def test_counts_overlapping_completed_time_once_in_delivered_hours(sample):
    assert client(sample, "CL01", W1).figures.delivered_h == Fraction(19, 2)


def test_counts_overlapping_booked_time_once_in_scheduled_hours_whatever_the_statuses(sample):
    assert client(sample, "CL05", W2).figures.scheduled_h == 9


def test_counts_every_status_in_scheduled_hours_but_only_completed_sessions_in_delivered_hours(sample):
    figures = client(sample, "CL04", W2).figures
    assert (figures.scheduled_h, figures.delivered_h) == (12, 5)


def test_counts_overlapping_pairs_and_the_delivered_hours_they_would_add_if_counted_twice(sample):
    assert sample.overlap_pairs == 2
    assert sample.overlap_hours == 1


# §5: the two parts of the gap always add up to the hours short
def test_splits_hours_short_into_not_booked_and_booked_but_not_delivered(sample):
    figures = client(sample, "CL01", W1).figures
    assert (figures.short_h, figures.not_booked_h, figures.booked_not_delivered_h) == (Fraction(5, 2), Fraction(1, 2), 2)


def test_puts_all_of_the_hours_short_in_booked_but_not_delivered_and_flags_booked_over_authorized(sample):
    figures = client(sample, "CL04", W2).figures
    assert (figures.short_h, figures.not_booked_h, figures.booked_not_delivered_h) == (5, 0, 5)
    assert figures.over_booked_h == 2


def test_puts_all_of_the_hours_short_in_not_booked_when_a_client_has_no_sessions(sample):
    figures = client(sample, "CL03", W2).figures
    assert (figures.short_h, figures.not_booked_h, figures.booked_not_delivered_h) == (8, 8, 0)


def test_floors_hours_short_at_0_when_delivered_is_above_authorized():
    tables = tables_for(week_of_9_nov("CL01", 180, 180, 180, 180), [authorization("CL01", 10)])
    assert client(tables, "CL01", W2).figures.short_h == 0


# §6 and S3: just below, exactly at and just above the 80% line
def test_marks_a_client_just_below_80_percent_as_behind(sample):
    assert client(sample, "CL01", W1).figures.behind


def test_does_not_mark_a_client_at_exactly_80_percent_as_behind(sample):
    assert not client(sample, "CL02", W1).figures.behind


def test_does_not_mark_a_client_at_exactly_80_percent_as_behind_when_authorized_hours_are_prorated_by_day():
    # 25 h/week prorated as floats sums to 25.000000000000004, which would put exactly 20 h below the line.
    tables = tables_for(week_of_9_nov("CL01", 240, 240, 240, 240, 240), [authorization("CL01", 25)])
    figures = client(tables, "CL01", W2).figures
    assert (figures.authorized_h, figures.delivered_h) == (25, 20)
    assert not figures.behind


def test_does_not_mark_a_client_just_above_80_percent_as_behind():
    tables = tables_for(week_of_9_nov("CL01", 240, 245), [authorization("CL01", 10)])
    assert not client(tables, "CL01", W2).figures.behind


# §6: time that's already delivered can't count again
def test_marks_a_client_behind_as_may_clear_when_completed_plus_not_recorded_time_reaches_80_percent(sample):
    assert client(sample, "CL04", W2).may_clear


def test_does_not_count_not_recorded_time_that_overlaps_delivered_time_toward_may_clear(sample):
    assert not client(sample, "CL05", W2).may_clear


def test_never_marks_a_client_who_is_not_behind_as_may_clear(sample):
    assert not client(sample, "CL02", W1).may_clear


# S1: every center appears every week, and a blank says why it's blank
def test_gives_a_center_with_no_authorized_hours_no_delivered_percent_and_does_not_mark_it_behind():
    tables = tables_for(week_of_9_nov("CL01", 300), [authorization("CL01", 10)],
                        center_names={"C1": "Alder", "C2": "Birch"})
    birch = center(tables, "C2", W2)
    assert birch.figures.authorized_h == 0
    assert birch.figures.delivered_pct is None
    assert not birch.figures.behind
    assert birch.rank is None


# §4: a center figure is the sum of its clients, and whether it's behind comes from its totals
def test_sums_center_figures_from_its_clients_without_netting_one_client_against_another(sample):
    figures = center(sample, "C2", W2).figures
    assert (figures.authorized_h, figures.scheduled_h, figures.delivered_h, figures.not_recorded_h) == (32, 21, 14, 6)
    assert (figures.short_h, figures.not_booked_h, figures.booked_not_delivered_h, figures.over_booked_h) == (18, 13, 5, 2)


def test_judges_whether_a_center_is_behind_from_its_totals(sample):
    alder = center(sample, "C1", W2)
    assert alder.figures.delivered_pct == Fraction(20, 24)
    assert not alder.figures.behind
    assert alder.clients_behind == 1


def test_counts_the_weeks_each_center_and_client_was_behind(sample):
    assert (center(sample, "C1", W2).weeks_behind, center(sample, "C2", W2).weeks_behind) == (1, 2)
    assert [client(sample, client_id, W2).weeks_behind for client_id in ("CL01", "CL02", "CL05")] == [2, 0, 1]


# §6: the ranking says where to look first, and gives check d its target
def test_ranks_those_behind_by_most_hours_short_then_by_lower_delivered_percent(sample):
    ranks = {row.client_id: row.rank for row in sample.client_weeks if row.week == W2 and row.rank}
    assert ranks == {"CL03": 1, "CL04": 2, "CL05": 3, "CL01": 4}


def test_breaks_a_full_ranking_tie_with_the_lower_id():
    tied = tables_for(week_of_9_nov("CL01", 300) + week_of_9_nov("CL02", 300),
                      [authorization("CL01", 10), authorization("CL02", 10)]).client_weeks
    reranked = with_weeks_behind_and_rank(list(reversed(tied)), lambda row: row.client_id)
    assert {row.client_id: row.rank for row in reranked} == {"CL01": 1, "CL02": 2}


def test_does_not_rank_a_center_or_client_that_is_not_behind(sample):
    assert client(sample, "CL02", W2).rank is None
    assert center(sample, "C1", W2).rank is None
