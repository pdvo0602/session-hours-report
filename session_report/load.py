import csv
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from pathlib import Path

# The columns we read from each file. In the four master files, the first column is the ID.
COLUMNS = {
    "centers.csv": ("center_id", "center_name", "region"),
    "clients.csv": ("client_id", "home_center_id"),
    "therapists.csv": ("therapist_id", "home_center_id"),
    "authorizations.csv": ("authorization_id", "client_id", "authorized_hours_per_week", "start_date", "end_date"),
    "sessions.csv": (
        "session_id", "client_id", "therapist_id", "center_id",
        "scheduled_start", "duration", "status", "last_updated",
    ),
}
MASTER_FILES = ("centers.csv", "clients.csv", "therapists.csv", "authorizations.csv")


class ExportError(Exception):
    pass


@dataclass(frozen=True)
class RawRow:
    line: int
    values: dict[str, str]


@dataclass(frozen=True)
class Authorization:
    client_id: str
    hours_per_week: Fraction
    start: date
    end: date


@dataclass(frozen=True)
class Export:
    center_names: dict[str, str]
    home_centers: dict[str, str]
    authorizations: tuple[Authorization, ...]
    sessions: tuple[RawRow, ...]
    center_regions: dict[str, str]


def load(data_dir) -> Export:
    rows = {file: read_csv(Path(data_dir) / file) for file in COLUMNS}
    for file in MASTER_FILES:
        check_rows(file, rows[file])
    center_names = {row.values["center_id"]: row.values["center_name"] for row in rows["centers.csv"]}
    # §3: each region is spelled one way, so "NORTH " and "North" are one region, not half of one each
    center_regions = {row.values["center_id"]: " ".join(row.values["region"].split()).title()
                      for row in rows["centers.csv"]}
    home_centers = {row.values["client_id"]: row.values["home_center_id"] for row in rows["clients.csv"]}
    check_references("clients.csv", rows["clients.csv"], "home_center_id", center_names, "centers.csv")
    check_references("therapists.csv", rows["therapists.csv"], "home_center_id", center_names, "centers.csv")
    check_references("authorizations.csv", rows["authorizations.csv"], "client_id", home_centers, "clients.csv")
    authorizations = tuple(to_authorization(row) for row in rows["authorizations.csv"])
    return Export(center_names, home_centers, authorizations, tuple(rows["sessions.csv"]), center_regions)


def read_csv(path: Path) -> list[RawRow]:
    if not path.exists():
        raise ExportError(f"{path.name}: file is missing")
    with path.open(newline="", encoding="utf-8") as f:
        reader = csv.DictReader(f)
        missing = [column for column in COLUMNS[path.name] if column not in (reader.fieldnames or [])]
        if missing:
            raise ExportError(f"{path.name}: missing column {', '.join(missing)}")
        return [RawRow(line, values) for line, values in enumerate(reader, start=2)]


def check_rows(file: str, rows: list[RawRow]) -> None:
    id_column = COLUMNS[file][0]
    seen = set()
    for row in rows:
        for column in COLUMNS[file]:
            if not (row.values[column] or "").strip():
                raise ExportError(f"{file} line {row.line}: blank {column}")
        if row.values[id_column] in seen:
            raise ExportError(f"{file} line {row.line}: duplicate {id_column} {row.values[id_column]}")
        seen.add(row.values[id_column])


def check_references(file: str, rows: list[RawRow], column: str, known, known_file: str) -> None:
    for row in rows:
        if row.values[column] not in known:
            raise ExportError(f"{file} line {row.line}: {column} {row.values[column]} is not in {known_file}")


def to_authorization(row: RawRow) -> Authorization:
    return Authorization(
        client_id=row.values["client_id"],
        hours_per_week=parse_authorization_field(row, "authorized_hours_per_week", Fraction),
        start=parse_authorization_field(row, "start_date", date.fromisoformat),
        end=parse_authorization_field(row, "end_date", date.fromisoformat),
    )


def parse_authorization_field(row: RawRow, column: str, parser):
    try:
        return parser(row.values[column])
    except ValueError:
        raise ExportError(
            f"authorizations.csv line {row.line}: {column} {row.values[column]!r} does not parse"
        ) from None
