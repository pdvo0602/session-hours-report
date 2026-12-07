from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from datetime import date, timedelta
from fractions import Fraction
from itertools import combinations

from session_report.clean import Cleaned, Session, is_authorized
from session_report.load import Authorization, Export

BEHIND_LINE = Fraction(4, 5)  # §6: behind = delivered below 80% of authorized
ZERO = Fraction(0)


@dataclass(frozen=True)
class Figures:
    authorized_h: Fraction
    scheduled_h: Fraction
    delivered_h: Fraction
    not_recorded_h: Fraction
    short_h: Fraction
    not_booked_h: Fraction
    booked_not_delivered_h: Fraction
    over_booked_h: Fraction
    delivered_pct: Fraction | None
    behind: bool


@dataclass(frozen=True)
class ClientWeek:
    client_id: str
    center_id: str
    week: date
    figures: Figures
    may_clear: bool
    weeks_behind: int = 0
    rank: int | None = None


@dataclass(frozen=True)
class CenterWeek:
    center_id: str
    week: date
    figures: Figures
    clients_behind: int
    weeks_behind: int = 0
    rank: int | None = None


@dataclass(frozen=True)
class Tables:
    weeks: tuple[date, ...]
    client_weeks: tuple[ClientWeek, ...]
    center_weeks: tuple[CenterWeek, ...]
    overlap_pairs: int
    overlap_hours: Fraction  # delivered hours that counting overlaps twice would add


def build_tables(export: Export, cleaned: Cleaned) -> Tables:
    weeks = report_weeks(cleaned.sessions)
    sessions_by_client_week = defaultdict(list)
    for session in cleaned.sessions:
        sessions_by_client_week[session.client_id, session.week].append(session)

    # P5: rows come from authorizations, so a client with no sessions still gets one every week.
    client_weeks = [
        client_week(client_id, export.home_centers[client_id], week, export.authorizations,
                    sessions_by_client_week.get((client_id, week), []))
        for client_id in sorted({a.client_id for a in export.authorizations})
        for week in weeks
        if is_authorized(client_id, week, export.authorizations)
    ]
    center_weeks = [
        center_week(center_id, week, [row for row in client_weeks if row.center_id == center_id and row.week == week])
        for center_id in sorted(export.center_names)
        for week in weeks
    ]
    return Tables(
        weeks,
        with_weeks_behind_and_rank(client_weeks, lambda row: row.client_id),
        with_weeks_behind_and_rank(center_weeks, lambda row: row.center_id),
        *overlaps(sessions_by_client_week.values()),
    )


def report_weeks(sessions: tuple[Session, ...]) -> tuple[date, ...]:
    first = min(session.week for session in sessions)
    last = max(session.week for session in sessions)
    return tuple(first + timedelta(weeks=i) for i in range((last - first).days // 7 + 1))


def client_week(client_id: str, center_id: str, week: date,
                authorizations: tuple[Authorization, ...], sessions: list[Session]) -> ClientWeek:
    figures = client_figures(
        authorized=authorized_hours(client_id, week, authorizations),
        scheduled=union_hours(sessions),
        delivered=union_hours(completed(sessions)),
        not_recorded=union_hours([s for s in sessions if s.status == "not_recorded"]),
    )
    could_be_delivered = union_hours([s for s in sessions if s.status in ("completed", "not_recorded")])
    may_clear = figures.behind and could_be_delivered >= BEHIND_LINE * figures.authorized_h
    return ClientWeek(client_id, center_id, week, figures, may_clear)


def center_week(center_id: str, week: date, clients: list[ClientWeek]) -> CenterWeek:
    figures = [row.figures for row in clients]

    def total(field):
        return sum((getattr(f, field) for f in figures), ZERO)

    authorized, delivered = total("authorized_h"), total("delivered_h")
    delivered_pct, behind = delivered_pct_and_behind(delivered, authorized)
    # §4: every figure, the gap split included, is the sum of the clients', so no client nets out another.
    center_figures = Figures(
        authorized_h=authorized, scheduled_h=total("scheduled_h"), delivered_h=delivered,
        not_recorded_h=total("not_recorded_h"), short_h=total("short_h"), not_booked_h=total("not_booked_h"),
        booked_not_delivered_h=total("booked_not_delivered_h"), over_booked_h=total("over_booked_h"),
        delivered_pct=delivered_pct, behind=behind,
    )
    return CenterWeek(center_id, week, center_figures, clients_behind=sum(f.behind for f in figures))


def client_figures(authorized: Fraction, scheduled: Fraction, delivered: Fraction, not_recorded: Fraction) -> Figures:
    short = max(ZERO, authorized - delivered)
    not_booked = max(ZERO, authorized - scheduled)
    delivered_pct, behind = delivered_pct_and_behind(delivered, authorized)
    return Figures(
        authorized_h=authorized, scheduled_h=scheduled, delivered_h=delivered, not_recorded_h=not_recorded,
        short_h=short, not_booked_h=not_booked, booked_not_delivered_h=short - not_booked,
        over_booked_h=max(ZERO, scheduled - authorized), delivered_pct=delivered_pct, behind=behind,
    )


def delivered_pct_and_behind(delivered: Fraction, authorized: Fraction) -> tuple[Fraction | None, bool]:
    if authorized == 0:
        return None, False  # S1: with nothing authorized there's no % to show, and nothing to fall behind on
    return delivered / authorized, delivered < BEHIND_LINE * authorized


def with_weeks_behind_and_rank(rows: list, id_of) -> tuple:
    weeks_behind = Counter(id_of(row) for row in rows if row.figures.behind)
    ranks = {}
    for week in {row.week for row in rows}:
        behind = [row for row in rows if row.week == week and row.figures.behind]
        behind.sort(key=lambda row: (-row.figures.short_h, row.figures.delivered_pct, id_of(row)))
        ranks.update({(id_of(row), week): rank for rank, row in enumerate(behind, start=1)})
    return tuple(replace(row, weeks_behind=weeks_behind[id_of(row)], rank=ranks.get((id_of(row), row.week)))
                 for row in rows)


def ranked(rows, week: date) -> list:
    """Those behind in the given week, in rank order."""
    return sorted((row for row in rows if row.week == week and row.rank), key=lambda row: row.rank)


def authorized_hours(client_id: str, week: date, authorizations: tuple[Authorization, ...]) -> Fraction:
    # P8: each day gets 1/7 of whichever weekly rate is active that day.
    days = [week + timedelta(days=i) for i in range(7)]
    return sum((a.hours_per_week / 7 for day in days for a in authorizations
                if a.client_id == client_id and a.start <= day <= a.end), ZERO)


def completed(sessions: list[Session]) -> list[Session]:
    return [s for s in sessions if s.status == "completed"]


def union_hours(sessions: list[Session]) -> Fraction:
    # P9: a client's overlapping time counts once.
    minutes = 0
    covered_until = None
    for session in sorted(sessions, key=lambda s: s.start):
        start = session.start if covered_until is None else max(session.start, covered_until)
        if session.end > start:
            minutes += (session.end - start) // timedelta(minutes=1)
        covered_until = session.end if covered_until is None else max(covered_until, session.end)
    return Fraction(minutes, 60)


def overlaps(client_week_sessions) -> tuple[int, Fraction]:
    """Pairs of a client's sessions that overlap, and the delivered hours that counting them twice would add."""
    pairs = sum(1 for group in client_week_sessions for a, b in combinations(group, 2)
                if a.start < b.end and b.start < a.end)
    counted_twice = sum((Fraction(sum(s.minutes for s in completed(group)), 60) - union_hours(completed(group))
                         for group in client_week_sessions), ZERO)
    return pairs, counted_twice
