import json

from session_report.note import check
from tests.data.sample_cards import CARDS

# The walkthrough's correct note (WALKTHROUGH.md §5.2).
CORRECT_NOTE = [
    "Week of 9 Nov 2026: 1 of 2 centers behind, 4 of 5 clients behind; only Alder on track.",
    "Birch: 43% delivered, 18.0 h short, 2 of 2 weeks behind; most of the gap not booked "
    "(13.0 h not booked, 5.0 h booked but not delivered).",
    "CL03 (Birch): no sessions in 2 weeks, 8.0 h short.",
    "CL04 (Birch): 50% delivered, 5.0 h short; may clear once outcomes are recorded.",
    "CL05 (Birch): 64% delivered, 5.0 h short. CL01 (Alder): 71% delivered, 4.0 h short.",
    "Open: 2 sessions (6.0 h) with no recorded outcome; 1 flagged client may clear.",
]


def check_bullets(*bullets):
    return check(json.dumps({"bullets": list(bullets)}), CARDS)


def failed_checks(result):
    return {failure.check for failure in result.failures}


# A correct note passes: rejecting one would turn every week into a banner
def test_passes_a_correct_note_unchanged_and_counts_the_numbers_it_checked():
    result = check_bullets(*CORRECT_NOTE)
    assert result.failures == ()
    assert result.bullets == tuple(CORRECT_NOTE)
    assert result.numbers_checked == 18


# Check a: no number or claim word outside a card phrase (S4(1))
def test_rejects_a_number_that_is_on_no_card():
    assert "a" in failed_checks(check_bullets("Birch: 19.0 h short."))


def test_rejects_a_share_phrase_that_is_on_no_card():
    assert "a" in failed_checks(check_bullets("Birch: about half of the gap not booked."))


def test_rejects_a_number_word_outside_a_card_phrase():
    assert "a" in failed_checks(check_bullets("Birch: 18.0 h short across two weeks."))


def test_rejects_a_negation_outside_a_card_phrase():
    assert "a" in failed_checks(check_bullets("Birch is not behind."))


def test_rejects_a_quantifier_outside_a_card_phrase():
    assert "a" in failed_checks(check_bullets("Only Birch is behind."))


def test_rejects_a_client_written_any_other_way_than_its_card_name():
    assert "a" in failed_checks(check_bullets("CL05 (Alder): 64% delivered."))


# Check b: a true number next to the wrong name is wrong (S4(1), Interpretation 5)
def test_rejects_a_phrase_that_belongs_to_a_different_center_or_client():
    assert "b" in failed_checks(check_bullets("CL05 (Birch): 8.0 h short."))


def test_rejects_a_phrase_shared_by_other_cards_when_the_named_one_does_not_have_it():
    assert "b" in failed_checks(check_bullets("Birch: 5.0 h short."))


def test_rejects_a_center_or_client_phrase_in_a_sentence_that_names_no_one():
    assert "b" in failed_checks(check_bullets("Its gap: 13.0 h not booked."))


def test_rejects_an_overall_phrase_in_a_sentence_that_names_a_center_or_client():
    assert "b" in failed_checks(check_bullets("Birch: 1 of 2 centers behind."))


def test_passes_a_sentence_naming_several_clients_when_each_one_owns_every_phrase():
    assert check_bullets("CL04 (Birch) and CL05 (Birch): 5.0 h short.").failures == ()


def test_rejects_a_sentence_naming_several_clients_when_one_of_them_does_not_own_a_phrase():
    assert "b" in failed_checks(check_bullets("CL03 (Birch) and CL04 (Birch): 5.0 h short."))


# Check c: naming someone without a card is a false "behind" claim (S4(1))
def test_rejects_an_on_track_center_named_outside_the_overall_on_track_phrase():
    assert "c" in failed_checks(check_bullets("Alder is also behind."))


def test_rejects_naming_a_client_who_has_no_card():
    assert "c" in failed_checks(check_bullets("CL02 (Alder) is behind."))
