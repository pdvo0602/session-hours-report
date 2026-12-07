from dataclasses import dataclass
from fractions import Fraction

from session_report.clean import Cleaned
from session_report.load import Export
from session_report.report import client_name, count, day, hours, percent
from session_report.tables import CenterWeek, ClientWeek, Tables, ranked

TOP_CLIENTS = 10
SHARE_BANDS = (  # §8: each band's lowest share, highest band first
    (Fraction(1), "all"), (Fraction(9, 10), "almost all"), (Fraction(3, 5), "most"), (Fraction(1, 2), "about half"),
)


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


def build_cards(export: Export, cleaned: Cleaned, tables: Tables) -> Cards:
    weeks = tables.weeks

    def name_of_client(client_id):
        return client_name(client_id, export.center_names[export.home_centers[client_id]])

    return Cards(
        overall=overall_phrases(export, cleaned, tables),
        centers=tuple(
            Card(export.center_names[row.center_id], center_phrases(row, len(weeks)))
            for row in ranked(tables.center_weeks, weeks[-1])
        ),
        clients=tuple(
            Card(name_of_client(row.client_id), client_phrases(row, tables.client_weeks, len(weeks)))
            for row in ranked(tables.client_weeks, weeks[-1])[:TOP_CLIENTS]
        ),
        names=frozenset([*export.center_names.values(), *map(name_of_client, export.home_centers)]),
    )


def overall_phrases(export: Export, cleaned: Cleaned, tables: Tables) -> tuple[str, ...]:
    last_week = tables.weeks[-1]
    centers = [row for row in tables.center_weeks if row.week == last_week]
    clients = [row for row in tables.client_weeks if row.week == last_week]
    on_track = sorted(export.center_names[row.center_id] for row in centers if not row.figures.behind)
    not_recorded = [s for s in cleaned.sessions if s.week == last_week and s.status == "not_recorded"]
    not_recorded_h = sum((row.figures.not_recorded_h for row in clients), Fraction(0))
    phrases = [
        f"week of {day(last_week)}",
        f"{sum(row.figures.behind for row in centers)} of {count(len(centers), 'center')} behind",
        f"{sum(row.figures.behind for row in clients)} of {count(len(clients), 'client')} behind",
    ]
    if on_track:
        phrases.append(f"only {', '.join(on_track)} on track")
    phrases += [
        f"{count(len(not_recorded), 'session')} ({hours(not_recorded_h)} h) with no recorded outcome",
        f"{count(sum(row.may_clear for row in clients), 'flagged client')} may clear",
    ]
    return tuple(phrases)


def center_phrases(row: CenterWeek, n_weeks: int) -> tuple[str, ...]:
    figures = row.figures
    phrases = [
        f"{percent(figures.delivered_pct)} delivered",
        f"{hours(figures.short_h)} h short",
        f"{row.weeks_behind} of {count(n_weeks, 'week')} behind",
        f"{hours(figures.not_booked_h)} h not booked",
        f"{hours(figures.booked_not_delivered_h)} h booked but not delivered",
        share_phrase(figures.not_booked_h, figures.booked_not_delivered_h),
        f"{count(row.clients_behind, 'client')} behind",
    ]
    if figures.not_recorded_h > 0:
        phrases.append(f"{hours(figures.not_recorded_h)} h with no recorded outcome")
    return tuple(phrases)


def client_phrases(row: ClientWeek, client_weeks: tuple[ClientWeek, ...], n_weeks: int) -> tuple[str, ...]:
    phrases = [f"{percent(row.figures.delivered_pct)} delivered", f"{hours(row.figures.short_h)} h short"]
    if all(other.figures.scheduled_h == 0 for other in client_weeks if other.client_id == row.client_id):
        phrases.append(f"no sessions in {count(n_weeks, 'week')}")
    elif row.figures.scheduled_h == 0:
        phrases.append("no sessions this week")
    if row.may_clear:
        phrases.append("may clear once outcomes are recorded")
    return tuple(phrases)


def share_phrase(not_booked: Fraction, booked_not_delivered: Fraction) -> str:
    # §8: describes the larger part of the gap; an even split describes not booked.
    part, label = (
        (not_booked, "not booked") if not_booked >= booked_not_delivered
        else (booked_not_delivered, "booked but not delivered")
    )
    share = part / (not_booked + booked_not_delivered)
    band = next(name for lowest, name in SHARE_BANDS if share >= lowest)
    return f"{band} of the gap {label}"
