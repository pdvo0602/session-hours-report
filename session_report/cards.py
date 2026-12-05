from dataclasses import dataclass


@dataclass(frozen=True)
class Card:
    name: str
    phrases: tuple[str, ...]


@dataclass(frozen=True)
class Cards:
    overall: tuple[str, ...]
    centers: tuple[Card, ...]  # centers behind, in rank order
    clients: tuple[Card, ...]  # top 10 clients behind, in rank order
    names: frozenset[str]  # every center and client name in the data, cards or not
