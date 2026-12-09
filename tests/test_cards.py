from datetime import date, datetime, timedelta
from fractions import Fraction

import pytest

from session_report.cards import Card, build_cards, share_phrase
from session_report.clean import Cleaned, Session, clean, week_of
from session_report.load import Authorization, Export, load
from session_report.tables import build_tables
from tests.data import SAMPLE_EXPORT
from tests.data.sample_cards import CARDS


@pytest.fixture(scope="module")
def sample():
    export = load(SAMPLE_EXPORT)
    cleaned = clean(export)
    return build_cards(export, cleaned, build_tables(export, cleaned))


@pytest.fixture(scope="module")
def eleven_clients():
    # One week. CL01 to CL10 deliver 5.0 h down to 0.5 h of their 10 h, and CL11 has no sessions,
    # so CL11 is the most hours short (10.0 h) and CL01 the least (5.0 h). Alder: 27.5 of 110 h.
    return cards_for(
        [completed(f"CL{k:02}", 9, (11 - k) * 30) for k in range(1, 11)],
        [f"CL{k:02}" for k in range(1, 12)],
    )


def cards_for(sessions, client_ids):
    export = Export(
        center_names={"C1": "Alder"},
        home_centers={client_id: "C1" for client_id in client_ids},
        authorizations=tuple(
            Authorization(client_id, Fraction(10), date(2026, 10, 1), date(2027, 3, 31)) for client_id in client_ids
        ),
        sessions=(),
        center_regions={"C1": "North"},
    )
    cleaned = Cleaned(tuple(sessions), ledger=(), export_time=datetime(2026, 11, 30))
    return build_cards(export, cleaned, build_tables(export, cleaned))


def completed(client_id, november_day, minutes, status="completed"):
    start = datetime(2026, 11, november_day, 9)
    return Session(f"{client_id} {november_day}", client_id, "C1", week_of(start), start,
                   start + timedelta(minutes=minutes), minutes, status)


def share(not_booked, booked_not_delivered):
    return share_phrase(Fraction(not_booked), Fraction(booked_not_delivered))


# §8: the checker trusts the cards, so a wrong phrase on a card can't be caught later
def test_writes_a_card_with_exactly_the_right_phrases_for_each_center_that_is_behind(sample):
    assert sample.centers == CARDS.centers


def test_leaves_out_the_no_recorded_outcome_phrase_for_a_center_that_has_none(eleven_clients):
    assert eleven_clients.centers == (Card("Alder", (
        "25% delivered",
        "82.5 h short",
        "1 of 1 week behind",
        "82.5 h not booked",
        "0.0 h booked but not delivered",
        "all of the gap not booked",
        "11 clients behind",
    )),)


# §8: a share phrase in the wrong band is a wrong claim
def test_describes_not_booked_when_it_is_the_larger_part_of_the_gap():
    assert share(13, 5) == "most of the gap not booked"  # 13 of 18 h: 72%


def test_describes_booked_but_not_delivered_when_it_is_the_larger_part_of_the_gap():
    assert share(5, 13) == "most of the gap booked but not delivered"  # 13 of 18 h: 72%
    assert share(9, 11) == "about half of the gap booked but not delivered"  # 11 of 20 h: 55%


def test_puts_a_share_of_exactly_60_percent_in_most():
    assert share(6, 4) == "most of the gap not booked"  # 6 of 10 h: 60%
    assert share(59, 41) == "about half of the gap not booked"  # 59 of 100 h: 59%


def test_puts_a_share_of_exactly_90_percent_in_almost_all():
    assert share(9, 1) == "almost all of the gap not booked"  # 9 of 10 h: 90%
    assert share(89, 11) == "most of the gap not booked"  # 89 of 100 h: 89%


def test_uses_all_when_the_share_is_100_percent():
    assert share(5, 0) == "all of the gap not booked"
    assert share(0, 5) == "all of the gap booked but not delivered"
    assert share(999, 1) == "almost all of the gap not booked"  # 99.9%


def test_describes_not_booked_when_the_gap_splits_evenly():
    assert share(5, 5) == "about half of the gap not booked"


# §8: the only client numbers the note can use
def test_writes_a_card_with_exactly_the_right_phrases_for_each_client_behind_named_by_id_and_home_center(sample):
    assert sample.clients == CARDS.clients
    assert sample.names == CARDS.names


def test_adds_no_sessions_this_week_for_a_client_with_sessions_only_in_earlier_weeks():
    # CL01 delivers 10 of 10 h in the week of 2 Nov and books nothing in the week of 9 Nov; CL02 is on track.
    cards = cards_for([completed("CL01", 2, 600), completed("CL02", 9, 600)], ["CL01", "CL02"])
    assert cards.clients == (Card("CL01 (Alder)", ("0% delivered", "10.0 h short", "no sessions this week")),)


def test_writes_cards_only_for_the_top_10_clients_behind(eleven_clients):
    # In rank order, most hours short first: CL11 (10.0 h) down to CL02 (5.5 h). CL01 (5.0 h) is 11th.
    assert [card.name for card in eleven_clients.clients] == [
        "CL11 (Alder)", "CL10 (Alder)", "CL09 (Alder)", "CL08 (Alder)", "CL07 (Alder)",
        "CL06 (Alder)", "CL05 (Alder)", "CL04 (Alder)", "CL03 (Alder)", "CL02 (Alder)",
    ]


# §8: the note's headline numbers
def test_writes_the_overall_card_with_exactly_the_right_phrases(sample):
    assert sample.overall == CARDS.overall


def test_counts_sessions_with_no_recorded_outcome_in_the_last_week_only():
    # CL01's not-recorded session is in the week of 2 Nov, so the week of 9 Nov has none.
    cards = cards_for([completed("CL01", 2, 120, "not_recorded"), completed("CL02", 9, 600)], ["CL01", "CL02"])
    assert "0 sessions (0.0 h) with no recorded outcome" in cards.overall


def test_leaves_out_the_on_track_phrase_when_every_center_is_behind(eleven_clients):
    assert eleven_clients.overall == (
        "week of 9 Nov 2026",
        "1 of 1 center behind",
        "11 of 11 clients behind",
        "0 sessions (0.0 h) with no recorded outcome",
        "0 flagged clients may clear",
    )
