import json
import re
from collections import defaultdict
from dataclasses import dataclass

from session_report.cards import Cards

# Check a: these words can state a count or flip a claim, so they're allowed only inside a card phrase.
NUMBER_WORDS = set(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy "
    "eighty ninety hundred thousand "
    "first second third fourth fifth sixth seventh eighth ninth tenth "
    "half halves thirds quarter quarters dozen dozens once twice double triple single couple pair".split()
)
SHARE_WORDS = {
    "most", "mostly", "majority", "minority", "almost", "nearly", "bulk", "fraction",
    "percent", "percentage", "portion", "proportion", "share", "much",
}
QUANTIFIERS = {
    "all", "every", "each", "only", "none", "both", "any", "either", "neither", "some",
    "many", "several", "few", "entire", "entirely", "whole", "alone", "sole", "solely",
    "everyone", "everybody", "everything",
}
NEGATIONS = {"not", "no", "never", "nor", "nobody", "nothing", "nowhere", "without", "cannot"}
CLAIM_WORDS = NUMBER_WORDS | SHARE_WORDS | QUANTIFIERS | NEGATIONS

OVERALL = None  # the owner of an overall phrase


@dataclass(frozen=True)
class Failure:
    check: str
    reason: str


@dataclass(frozen=True)
class CheckResult:
    bullets: tuple[str, ...]
    failures: tuple[Failure, ...]
    numbers_checked: int


def check(reply: str, cards: Cards) -> CheckResult:
    bullets = tuple(json.loads(reply)["bullets"])
    owners = phrase_owners(cards)
    with_card = {card.name for card in cards.centers + cards.clients}
    failures = []
    numbers_checked = 0
    for sentence in sentences(bullets):
        phrases, names, leftover = tick(sentence, owners, cards.names)
        failures += leftover_failures(sentence, leftover)
        failures += ownership_failures(sentence, phrases, names, owners)
        failures += name_failures(sentence, names, with_card)
        numbers_checked += sum(1 for phrase in phrases if re.search(r"\d", phrase))
    return CheckResult(bullets, tuple(failures), numbers_checked)


def phrase_owners(cards: Cards) -> dict[str, set]:
    owners = defaultdict(set)
    for phrase in cards.overall:
        owners[phrase.lower()].add(OVERALL)
    for card in cards.centers + cards.clients:
        for phrase in card.phrases:
            owners[phrase.lower()].add(card.name)
    return owners


def sentences(bullets: tuple[str, ...]) -> list[str]:
    return [s for bullet in bullets for s in re.split(r"(?<=[.!?])\s+", bullet.strip()) if s]


def tick(sentence: str, phrases, names) -> tuple[list[str], set[str], str]:
    # Phrases go first, because "only Alder on track" holds a name that belongs to the phrase.
    # Longest first, so "18.0 h short" is ticked whole and never as "8.0 h short".
    text = sentence
    found_phrases = []
    for phrase in sorted(phrases, key=len, reverse=True):
        text, hits = cut(text, phrase, re.IGNORECASE)
        found_phrases += [phrase] * hits
    found_names = set()
    for name in sorted(names, key=len, reverse=True):
        text, hits = cut(text, name, 0)
        if hits:
            found_names.add(name)
    return found_phrases, found_names, text


def cut(text: str, term: str, flags: int) -> tuple[str, int]:
    # Never inside a longer number or word: "5.0 h short" must not match in "15.0 h short".
    return re.subn(rf"(?<![\w.]){re.escape(term)}(?!\w)", " | ", text, flags=flags)


def leftover_failures(sentence: str, leftover: str) -> list[Failure]:
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", leftover.lower().replace("’", "'"))
    found = re.findall(r"\S*\d\S*", leftover) + [
        word for word in words if word in CLAIM_WORDS or word.endswith("n't")
    ]
    if not found:
        return []
    return [Failure("a", f"{', '.join(found)} outside any card phrase in: {sentence}")]


def ownership_failures(sentence: str, phrases: list[str], names: set[str], owners) -> list[Failure]:
    failures = []
    for phrase in phrases:
        if names:
            failures += [
                Failure("b", f"'{phrase}' is not on {name}'s card in: {sentence}")
                for name in sorted(names - owners[phrase])
            ]
        elif OVERALL not in owners[phrase]:
            failures.append(Failure("b", f"'{phrase}' needs the name of its center or client in: {sentence}"))
    return failures


def name_failures(sentence: str, names: set[str], with_card: set[str]) -> list[Failure]:
    return [
        Failure("c", f"{name} has no card, so it is not behind, in: {sentence}")
        for name in sorted(names - with_card)
    ]
