import json
import re
import unicodedata
from collections import defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path

import anthropic

from session_report.cards import Cards
from session_report.report import NoteOutcome

MAX_BULLETS = 6
MAX_WORDS = 150

# Check a: these words can state a count or flip a claim, so they're allowed only inside a card phrase.
# They're short, closed lists. Claude's other words are its own and aren't checked (PLAN.md §8, limit).
NUMBER_WORDS = set(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen "
    "fifteen sixteen seventeen eighteen nineteen twenty thirty forty fifty sixty seventy "
    "eighty ninety hundred hundreds thousand thousands million millions billion billions "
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
ROMAN_NUMERAL = re.compile(r"[IVXLCDM]{2,}")  # "VI weeks"; a lone "I" is a word

CHECK_NAMES = {  # as named in PLAN.md §8, for the banner
    "0": "shape", "a": "leftover numbers", "b": "ownership", "c": "names", "d": "priority", "f": "length",
}

OVERALL = None  # the owner of an overall phrase

MODEL = "claude-opus-5-5"
REPLY_SCHEMA = {
    "type": "object",
    "properties": {"bullets": {"type": "array", "items": {"type": "string"}}},
    "required": ["bullets"],
    "additionalProperties": False,
}
NOTE_RULES = f"""Write this week's note for the director of a group of therapy centers.
The cards below hold the only facts you may use. Cards are listed most urgent first.

The note covers:
- the headline, from the overall card;
- the centers behind, and why, from their gap phrases;
- the top clients behind;
- the sessions with no recorded outcome.

Rules:
- Copy card phrases exactly, word for word. Every number, count or share must be inside a card phrase.
- Name centers and clients exactly as written on their card, such as "CL0043 (Valley)". Name no one without a card.
- One center or client per sentence, using phrases from its own card only.
  Overall phrases go in sentences that name no one.
- Most urgent first: name the first center listed before anyone else, or the first client listed when no center is.
- Outside card phrases, write no numbers (in digits or in words), shares (most, half), quantifiers (all, only,
  every, none) or negations (not, no, never). Otherwise, use your own words.
- Use only the facts on the cards: no causes, judgements or comparisons of your own, no advice,
  and no change since last week.
- 1 to {MAX_BULLETS} bullets, {MAX_WORDS} words or fewer.

Reply with JSON: {{"bullets": ["...", "..."]}}"""


class NoCredentials(Exception):
    """No Claude credentials were found, so nothing was sent."""


class Refused(Exception):
    """Claude refused to write the note, even after the server-side fallback."""


@dataclass(frozen=True)
class Failure:
    check: str
    reason: str


@dataclass(frozen=True)
class CheckResult:
    bullets: tuple[str, ...]
    failures: tuple[Failure, ...]
    numbers_checked: int


def write_note(cards: Cards, ask, log_path: Path) -> NoteOutcome:
    """The note for the report's slot, or a banner instead; every run is recorded in log_path."""
    attempts = []
    try:
        outcome = draft_note(cards, ask, attempts)
    except NoCredentials:
        outcome = NoteOutcome(banner="AI note not run: no Claude credentials")
    except Refused:
        outcome = NoteOutcome(banner="AI note failed checks: Claude refused")
    except anthropic.APIError as error:  # only the SDK's own errors: a bug in our code still stops the run
        outcome = NoteOutcome(banner=f"AI note failed checks: API error ({type(error).__name__})")
    log = {"cards": card_data(cards), "attempts": attempts, "outcome": asdict(outcome)}
    log_path.write_text(json.dumps(log, indent=2), encoding="utf-8")
    return outcome


def draft_note(cards: Cards, ask, attempts: list) -> NoteOutcome:
    """§8: one retry, with the draft and its failed checks. Each attempt goes into attempts as it happens."""
    prompt = note_prompt(cards)
    for _ in range(2):
        reply = ask(prompt)
        result = check(reply, cards)
        attempts.append({"reply": reply, "failures": [asdict(failure) for failure in result.failures]})
        if not result.failures:
            return NoteOutcome(result.bullets, result.numbers_checked)
        prompt = f"{note_prompt(cards)}\n\nYour last draft:\n{reply}\n\nIt failed these checks:\n" + "\n".join(
            f"- check {failure.check}: {failure.reason}" for failure in result.failures
        )
    failed = sorted({failure.check for failure in result.failures})
    return NoteOutcome(banner="AI note failed checks: " + ", ".join(CHECK_NAMES[name] for name in failed))


def note_prompt(cards: Cards) -> str:
    return f"{NOTE_RULES}\n\nCards:\n{json.dumps(card_data(cards), indent=2)}"


def card_data(cards: Cards) -> dict:
    """The cards as sent to Claude; the names of everyone without a card stay with the checker."""
    return {
        "overall": list(cards.overall),
        "centers": [asdict(card) for card in cards.centers],
        "clients": [asdict(card) for card in cards.clients],
    }


def ask_claude(prompt: str) -> str:
    client = anthropic.Anthropic()  # a key from ANTHROPIC_API_KEY, or the `ant auth login` sign-in
    if client.api_key is None and client.auth_token is None and client.credentials is None:
        raise NoCredentials()
    response = client.beta.messages.create(
        model=MODEL,
        max_tokens=16000,
        betas=["server-side-fallback-2026-07-01"],
        fallbacks="default",  # §8: a refused request is re-run on another model, server-side
        output_config={"effort": "medium", "format": {"type": "json_schema", "schema": REPLY_SCHEMA}},
        messages=[{"role": "user", "content": prompt}],
    )
    if response.stop_reason == "refusal":
        raise Refused()
    # A reply cut off before any text comes back empty, and check 0 fails it.
    return next((block.text for block in response.content if block.type == "text"), "")


def check(reply: str, cards: Cards) -> CheckResult:
    bullets, shape_problem = parse(reply)
    if shape_problem:
        return CheckResult((), (Failure("0", shape_problem),), 0)
    owners = phrase_owners(cards)
    with_card = {card.name for card in cards.centers + cards.clients}
    failures = []
    numbers_checked = 0
    names_in_order = []
    for sentence in sentences(bullets):
        phrases, names, leftover = tick(sentence, owners, cards.names)
        failures += leftover_failures(sentence, leftover)
        failures += ownership_failures(sentence, phrases, set(names), owners)
        failures += name_failures(sentence, set(names), with_card)
        numbers_checked += sum(1 for phrase in phrases if re.search(r"\d", phrase))
        names_in_order += names
    failures += priority_failures(names_in_order, cards)
    failures += length_failures(bullets)
    return CheckResult(bullets, tuple(failures), numbers_checked)


def parse(reply: str) -> tuple[tuple[str, ...], str | None]:
    """Check 0: the reply's bullets, or what's wrong with its shape."""
    try:
        data = json.loads(reply)
    except json.JSONDecodeError:
        return (), "the reply is not JSON"
    bullets = data.get("bullets") if isinstance(data, dict) else None
    if not isinstance(bullets, list) or not all(isinstance(bullet, str) for bullet in bullets):
        return (), "the reply has no list of text bullets"
    if not 1 <= len(bullets) <= MAX_BULLETS:
        return (), f"the reply has {len(bullets)} bullets, not 1 to {MAX_BULLETS}"
    return tuple(bullets), None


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


def tick(sentence: str, phrases, names) -> tuple[list[str], list[str], str]:
    # Phrases go first, because "only Alder on track" holds a name that belongs to the phrase.
    # Longest first, so "18.0 h short" is ticked whole and never as "8.0 h short",
    # and "CL03 (Birch)" is one client, never Birch. Names come back in order, for check d.
    text = sentence
    found_phrases = []
    for phrase in sorted(phrases, key=len, reverse=True):
        text, hits = re.subn(bounded(re.escape(phrase)), " ", text, flags=re.IGNORECASE)
        found_phrases += [phrase] * hits
    # Names in any capitals: "NORTHSIDE is behind." is still a claim about Northside.
    spelled = {name.lower(): name for name in names}
    any_name = bounded("|".join(re.escape(name) for name in sorted(names, key=len, reverse=True)))
    found_names = [spelled[name.lower()] for name in re.findall(any_name, text, flags=re.IGNORECASE)]
    return found_phrases, found_names, re.sub(any_name, " ", text, flags=re.IGNORECASE)


def bounded(pattern: str) -> str:
    # Never inside a longer number or word: "5.0 h short" must not match in "15.0 h short".
    return rf"(?<![\w.])(?:{pattern})(?!\w)"


def leftover_failures(sentence: str, leftover: str) -> list[Failure]:
    tokens = [token.strip(".,;:()") for token in leftover.split()]
    words = re.findall(r"[a-z]+(?:'[a-z]+)?", leftover.lower().replace("’", "'"))
    # Any numeric character counts as a number: digits, "½", "Ⅵ".
    found = [token for token in tokens if any(unicodedata.numeric(char, None) is not None for char in token)]
    found += [token for token in tokens if ROMAN_NUMERAL.fullmatch(token)]
    found += re.findall(r"(?<![\w.])[-+−–±]\d[\d.]*", sentence)  # a sign turns a card number into another one
    found += [word for word in words if word in CLAIM_WORDS or word.endswith("n't")]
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


def priority_failures(names_in_order: list[str], cards: Cards) -> list[Failure]:
    # §6: the top-ranked center, or the top-ranked client when no center is behind
    ranked = cards.centers or cards.clients
    if not ranked:
        return []
    most_urgent = ranked[0].name
    if not names_in_order:
        return [Failure("d", f"the note names no one, but {most_urgent} is the most urgent")]
    if names_in_order[0] != most_urgent:
        return [Failure("d", f"the note names {names_in_order[0]} first, but {most_urgent} is the most urgent")]
    return []


def length_failures(bullets: tuple[str, ...]) -> list[Failure]:
    words = sum(len(bullet.split()) for bullet in bullets)
    return [Failure("f", f"the note has {words} words, over {MAX_WORDS}")] if words > MAX_WORDS else []
