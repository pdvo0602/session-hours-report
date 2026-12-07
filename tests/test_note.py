import json

import anthropic
import httpx2

from session_report.cards import Card, Cards
from session_report.note import NoCredentials, Refused, check, write_note
from session_report.report import NoteOutcome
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


def reply(*bullets):
    return json.dumps({"bullets": list(bullets)})


def check_bullets(*bullets, cards=CARDS):
    return check(reply(*bullets), cards)


def with_sentence(sentence):
    """The walkthrough's correct note with one more sentence: a whole note, so only that sentence can make it fail."""
    return [*CORRECT_NOTE[:-1], f"{CORRECT_NOTE[-1]} {sentence}"]


def failed_checks(result):
    return {failure.check for failure in result.failures}


# A correct note passes: rejecting one would turn every week into a banner
def test_passes_a_correct_note_unchanged_and_counts_the_numbers_it_checked():
    result = check_bullets(*CORRECT_NOTE)
    assert result.failures == ()
    assert result.bullets == tuple(CORRECT_NOTE)
    assert result.numbers_checked == 18


# Check a: outside card phrases and names, only "and", "Open" and punctuation (S4(1))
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


UNBACKED_WORDS = [  # no card holds a judgement, a cause, a comparison, a trend or advice
    "fine", "good", "great", "well", "healthy", "strong", "solid", "okay", "ok", "on track", "ahead",
    "improving", "improved", "recovered", "recovering", "clear", "stable", "safe",
    "because", "due to", "caused", "cause", "causes", "as a result", "owing to", "driven by", "led to",
    "therefore", "thus", "hence",
    "better", "worse", "best", "worst", "most", "least", "biggest", "largest", "highest", "lowest", "greatest",
    "furthest", "than", "compared", "versus",
    "a staffing problem", "up from last week", "consider more sessions",
]


def test_rejects_a_judgement_cause_comparison_trend_or_advice_outside_a_card_phrase():
    sentences = [f"Birch: 18.0 h short, {words}." for words in UNBACKED_WORDS]
    assert [sentence for sentence in sentences if "a" not in failed_checks(check_bullets(sentence))] == []


def test_rejects_a_name_not_written_exactly_as_on_its_card():
    # Alder is on track, so this would be a false "behind" claim.
    assert "a" in failed_checks(check_bullets("ALDER is behind."))


def test_rejects_a_number_not_written_in_digits():
    for sentence in ("Birch: VI weeks behind.", "Birch: 18.0 h short, ½ of it.", "Birch is hundreds of hours short."):
        assert "a" in failed_checks(check_bullets(sentence))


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
    assert check_bullets(*with_sentence("CL04 (Birch) and CL05 (Birch): 5.0 h short.")).failures == ()


def test_rejects_a_sentence_naming_several_clients_when_one_of_them_does_not_own_a_phrase():
    assert "b" in failed_checks(check_bullets("CL03 (Birch) and CL04 (Birch): 5.0 h short."))


# Check c: naming someone without a card is a false "behind" claim (S4(1))
def test_rejects_an_on_track_center_named_outside_the_overall_on_track_phrase():
    assert "c" in failed_checks(check_bullets("Alder is also behind."))


def test_rejects_naming_a_client_who_has_no_card():
    assert "c" in failed_checks(check_bullets("CL02 (Alder) is behind."))


# Check 0 (S5): a malformed reply is never shown
def test_rejects_a_reply_that_is_plain_text():
    assert failed_checks(check("Birch: 43% delivered, 18.0 h short.", CARDS)) == {"0"}


def test_rejects_json_without_bullets_or_with_a_bullet_that_is_not_text():
    for malformed in (
        '{"points": ["Birch: 18.0 h short."]}',
        '["Birch: 18.0 h short."]',
        '{"bullets": "Birch: 18.0 h short."}',
        '{"bullets": ["Birch: 18.0 h short.", 18]}',
    ):
        assert failed_checks(check(malformed, CARDS)) == {"0"}


def test_rejects_a_reply_with_no_bullets_or_more_than_6():
    assert failed_checks(check_bullets()) == {"0"}
    assert failed_checks(check_bullets(*CORRECT_NOTE, "Birch: 18.0 h short.")) == {"0"}


# Check f (§8): 150 words or fewer, counted over the whole note
def test_passes_a_note_of_150_words_and_rejects_one_of_151():
    # The correct note has 97 words, so 53 more make 150. "and" is the one word check a lets through.
    assert check_bullets(*with_sentence(" ".join(["and"] * 53))).failures == ()
    assert "f" in failed_checks(check_bullets(*with_sentence(" ".join(["and"] * 54))))


# Check d (S4(2)): the note says where to look first
def test_rejects_a_note_whose_first_name_is_not_the_top_ranked_center():
    # The "(Birch)" in "CL03 (Birch)" belongs to the client, so the first name is CL03, not Birch.
    assert "d" in failed_checks(check_bullets("CL03 (Birch): 8.0 h short.", "Birch: 18.0 h short."))


def test_rejects_a_note_that_names_no_one_when_someone_is_behind():
    headline = "Week of 9 Nov 2026: 1 of 2 centers behind, 4 of 5 clients behind; only Alder on track."
    assert "d" in failed_checks(check_bullets(headline))


NO_CENTER_BEHIND = Cards(  # CL03 is 8.0 h short and CL01 4.0 h, so CL03 ranks first
    overall=("week of 9 Nov 2026", "0 of 2 centers behind", "2 of 5 clients behind", "only Alder, Birch on track"),
    centers=(),
    clients=(
        Card("CL03 (Birch)", ("0% delivered", "8.0 h short")),
        Card("CL01 (Alder)", ("71% delivered", "4.0 h short")),
    ),
    names=CARDS.names,
)


def test_requires_the_top_ranked_client_first_when_no_center_is_behind():
    top_first = ("CL03 (Birch): 8.0 h short.", "CL01 (Alder): 4.0 h short.")
    assert check_bullets(*top_first, cards=NO_CENTER_BEHIND).failures == ()
    assert "d" in failed_checks(check_bullets(*reversed(top_first), cards=NO_CENTER_BEHIND))


def test_passes_a_note_that_names_no_one_when_nobody_is_behind():
    nobody_behind = Cards(
        overall=("week of 9 Nov 2026", "0 of 2 centers behind", "0 of 5 clients behind", "only Alder, Birch on track"),
        centers=(), clients=(), names=CARDS.names,
    )
    headline = "Week of 9 Nov 2026: 0 of 2 centers behind, 0 of 5 clients behind; only Alder, Birch on track."
    assert check_bullets(headline, cards=nobody_behind).failures == ()


# §8 and S5: one retry; a failed draft is never shown; the report still arrives
class FakeClaude:
    """Plays back its replies in order, raising any that is an error, and keeps every prompt it was sent."""

    def __init__(self, *replies):
        self.replies = list(replies)
        self.prompts = []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        answer = self.replies.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


INVENTED_NUMBER = reply("Birch: 19.0 h short.")  # fails check a only


def test_shows_the_note_with_its_count_of_numbers_checked_when_the_first_reply_passes(tmp_path):
    claude = FakeClaude(reply(*CORRECT_NOTE))
    assert write_note(CARDS, claude, tmp_path / "note_log.json") == NoteOutcome(tuple(CORRECT_NOTE), 18)
    assert len(claude.prompts) == 1


def test_retries_once_with_the_draft_and_the_failed_checks_and_shows_the_retry_when_it_passes(tmp_path):
    claude = FakeClaude(INVENTED_NUMBER, reply(*CORRECT_NOTE))
    assert write_note(CARDS, claude, tmp_path / "note_log.json") == NoteOutcome(tuple(CORRECT_NOTE), 18)
    retry = claude.prompts[1]
    assert "Birch: 19.0 h short." in retry
    assert "19.0, h, short: not a card phrase, a card name, 'and' or 'Open'" in retry


def test_shows_the_banner_and_never_the_draft_when_both_replies_fail(tmp_path):
    opens_with_a_client = reply("CL03 (Birch): 8.0 h short.", "Birch: 18.0 h short.")  # fails check d only
    claude = FakeClaude(INVENTED_NUMBER, opens_with_a_client)
    outcome = write_note(CARDS, claude, tmp_path / "note_log.json")
    assert outcome == NoteOutcome(banner="AI note failed checks: priority")
    assert len(claude.prompts) == 2


def test_shows_the_banner_without_a_retry_on_a_refusal(tmp_path):
    claude = FakeClaude(Refused())
    outcome = write_note(CARDS, claude, tmp_path / "note_log.json")
    assert outcome == NoteOutcome(banner="AI note failed checks: Claude refused")
    assert len(claude.prompts) == 1


def test_shows_the_banner_without_a_retry_on_an_api_error(tmp_path):
    error = anthropic.APIConnectionError(request=httpx2.Request("POST", "https://api.anthropic.com/v1/messages"))
    claude = FakeClaude(error)
    outcome = write_note(CARDS, claude, tmp_path / "note_log.json")
    assert outcome == NoteOutcome(banner="AI note failed checks: API error (APIConnectionError)")
    assert len(claude.prompts) == 1


def test_shows_ai_note_not_run_and_never_calls_claude_when_there_are_no_credentials(tmp_path):
    claude = FakeClaude(NoCredentials())  # the real call raises this before sending anything
    outcome = write_note(CARDS, claude, tmp_path / "note_log.json")
    assert outcome == NoteOutcome(banner="AI note not run: no Claude credentials")
    assert len(claude.prompts) == 1


# §8: every note run is recorded, so we can learn from failures
def test_writes_the_run_log_with_the_cards_each_reply_each_check_result_and_the_outcome(tmp_path):  # smoke
    correct = reply(*CORRECT_NOTE)
    write_note(CARDS, FakeClaude(INVENTED_NUMBER, correct), tmp_path / "note_log.json")
    log = json.loads((tmp_path / "note_log.json").read_text(encoding="utf-8"))
    assert log["cards"]["centers"] == [{"name": "Birch", "phrases": list(CARDS.centers[0].phrases)}]
    assert [attempt["reply"] for attempt in log["attempts"]] == [INVENTED_NUMBER, correct]
    assert [[failure["check"] for failure in attempt["failures"]] for attempt in log["attempts"]] == [["a"], []]
    assert log["outcome"] == {"bullets": CORRECT_NOTE, "numbers_checked": 18, "banner": None}
