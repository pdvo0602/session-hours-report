import re
from dataclasses import dataclass
from datetime import date, datetime, timedelta

from session_report.load import Authorization, Export, ExportError, RawRow

STATUSES = {
    "completed": "completed", "complete": "completed",
    "cancelled": "cancelled", "canceled": "cancelled",
    "noshow": "no_show",
    "scheduled": "scheduled",
}
TIME_FORMAT = "%Y-%m-%d %H:%M"
MIN_MINUTES, MAX_MINUTES = 15, 480

SET_ASIDE, FIXED, FLAGGED = "set aside", "fixed", "flagged"


@dataclass(frozen=True)
class Session:
    session_id: str
    client_id: str
    center_id: str
    week: date
    start: datetime
    end: datetime
    minutes: int
    status: str


@dataclass(frozen=True)
class LedgerEntry:
    raw_row: RawRow
    session_id: str
    kind: str
    reason: str


@dataclass(frozen=True)
class Cleaned:
    sessions: tuple[Session, ...]
    ledger: tuple[LedgerEntry, ...]
    export_time: datetime


def clean(export: Export) -> Cleaned:
    export_time = latest_update(export.sessions)
    sessions = []
    ledger = []
    for records in group_by_session(export.sessions):
        newest, entries = pick_newest(records)
        ledger += entries
        if newest is not None:
            session, entries = read_session(newest, export, export_time)
            ledger += entries
            if session is not None:
                sessions.append(session)
    return Cleaned(tuple(sessions), tuple(ledger), export_time)


def latest_update(rows: tuple[RawRow, ...]) -> datetime:
    times = [time for row in rows if (time := read_time(row.values["last_updated"])) is not None]
    if not times:
        raise ExportError("sessions.csv: no readable last_updated, so the export time is unknown")
    return max(times)


def group_by_session(rows: tuple[RawRow, ...]) -> list[list[RawRow]]:
    groups = {}
    for row in rows:
        groups.setdefault(row.values["session_id"], []).append(row)
    return list(groups.values())


def pick_newest(records: list[RawRow]) -> tuple[RawRow | None, list[LedgerEntry]]:
    entries = []
    distinct = []
    for record in records:
        if any(record.values == kept.values for kept in distinct):
            entries.append(ledger_entry(record, SET_ASIDE, "exact copy"))
        else:
            distinct.append(record)

    # P3: an unreadable last_updated counts as the newest, so an older record never stands in for it.
    def updated(record):
        return read_time(record.values["last_updated"]) or datetime.max

    latest = max(updated(record) for record in distinct)
    newest = [record for record in distinct if updated(record) == latest]
    entries += [ledger_entry(record, SET_ASIDE, "older record") for record in distinct if updated(record) != latest]
    if len(newest) > 1:
        return None, entries + [ledger_entry(record, SET_ASIDE, "conflicting records") for record in newest]
    return newest[0], entries


def read_session(row: RawRow, export: Export, export_time: datetime) -> tuple[Session | None, list[LedgerEntry]]:
    values = row.values
    start = read_time(values["scheduled_start"])
    if start is None or read_time(values["last_updated"]) is None:
        return None, [ledger_entry(row, SET_ASIDE, "unreadable timestamp")]
    status = read_status(values["status"])
    if status is None:
        return None, [ledger_entry(row, SET_ASIDE, "unknown status")]
    duration = read_duration(values["duration"])
    if duration is None:
        return None, [ledger_entry(row, SET_ASIDE, "implausible duration")]
    client_id = values["client_id"]
    if client_id not in export.home_centers:
        return None, [ledger_entry(row, SET_ASIDE, "client not on roster")]
    week = week_of(start)
    if not is_authorized(client_id, week, export.authorizations):
        return None, [ledger_entry(row, SET_ASIDE, "no authorization that week")]

    minutes, in_seconds = duration
    session = Session(
        values["session_id"], client_id, export.home_centers[client_id], week,
        start, start + timedelta(minutes=minutes), minutes, settle_scheduled(status, start, export_time),
    )
    return session, fixes_and_flags(row, session, in_seconds)


def settle_scheduled(status: str, start: datetime, export_time: datetime) -> str:
    if status != "scheduled":
        return status
    return "not_recorded" if start < export_time else "upcoming"


def fixes_and_flags(row: RawRow, session: Session, in_seconds: bool) -> list[LedgerEntry]:
    values = row.values
    entries = []
    if values["status"] != read_status(values["status"]):
        entries.append(ledger_entry(row, FIXED, "status spelling"))
    if in_seconds:
        entries.append(ledger_entry(row, FIXED, "seconds"))
    if not values["center_id"].strip():
        entries.append(ledger_entry(row, FIXED, "blank center"))
    elif values["center_id"] != session.center_id:
        entries.append(ledger_entry(row, FIXED, "center differs"))
    if session.status == "not_recorded":
        entries.append(ledger_entry(row, FLAGGED, "not recorded"))
    return entries


def read_time(value: str) -> datetime | None:
    try:
        return datetime.strptime(value, TIME_FORMAT)
    except ValueError:
        return None


def read_status(value: str) -> str | None:
    return STATUSES.get(re.sub(r"[-_ ]", "", value.lower()))


def read_duration(value: str) -> tuple[int, bool] | None:
    """The duration in minutes, and whether it was given in seconds (P2)."""
    try:
        number = int(value)
    except ValueError:
        return None
    if MIN_MINUTES <= number <= MAX_MINUTES:
        return number, False
    if number % 60 == 0 and MIN_MINUTES <= number // 60 <= MAX_MINUTES:
        return number // 60, True
    return None


def week_of(moment: datetime) -> date:
    return moment.date() - timedelta(days=moment.weekday())


def is_authorized(client_id: str, week: date, authorizations: tuple[Authorization, ...]) -> bool:
    week_end = week + timedelta(days=6)
    return any(a.client_id == client_id and a.start <= week_end and a.end >= week for a in authorizations)


def ledger_entry(row: RawRow, kind: str, reason: str) -> LedgerEntry:
    return LedgerEntry(row, row.values["session_id"], kind, reason)
