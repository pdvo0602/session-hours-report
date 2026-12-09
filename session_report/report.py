import math
from collections import Counter
from dataclasses import dataclass
from datetime import date
from fractions import Fraction
from html import escape

from session_report.clean import FIXED, SET_ASIDE, Cleaned
from session_report.load import Export
from session_report.tables import Figures, Tables, ranked

RULE = "A center or client is behind when it delivered less than 80% of its authorized hours that week."
GRID_KEY = "Each cell is the delivered % for that week. Shaded: behind. –: no hours authorized that week."
NOT_COUNTED = {  # set-aside reasons whose sessions are missing from every hour figure
    "client not on roster": "Client not in the client list",
    "no authorization that week": "Client has no authorized hours that week",
    "unknown status": "Status that isn't completed, cancelled, no-show or scheduled, in any spelling",
    "implausible duration": "Session length that isn't 15 minutes to 8 hours",
    "unreadable timestamp": "Date or time that can't be read",
    "conflicting records": "Two versions of a session, updated at the same time, that disagree",
}
REPEATS = ("exact copy", "older record")
CORRECTED = {  # repeats and fixes that leave every hour figure right
    "exact copy": "Same session listed more than once",
    "older record": "Same session listed more than once",
    "status spelling": "Status typed a non-standard way, such as COMPLETE or No-Show",
    "seconds": "Session length recorded in seconds instead of minutes",
    "blank center": "No center on the session",
    "center differs": "Center on the session isn't the client's home center",
}
FIGURE_COLUMNS = (
    "authorized", "scheduled", "delivered", "delivered %", "hours short",
    "not booked", "booked but not delivered", "not recorded",
)
CSS = """
body { font-family: system-ui, sans-serif; margin: 2rem auto; max-width: 84rem; color: #222; }
h1 { font-size: 1.4rem; } h2 { font-size: 1.1rem; margin-top: 2rem; }
table { border-collapse: collapse; font-size: 0.9rem; }
th, td { border-bottom: 1px solid #ddd; padding: 0.3rem 0.6rem; text-align: right; }
th:first-child, td:first-child { text-align: left; }
td { white-space: nowrap; }
h3 { font-size: 0.95rem; margin: 1.5rem 0 0.4rem; }
#data-quality th, #data-quality td { text-align: left; white-space: normal; vertical-align: top; }
tr.behind td, td.behind { background: #fdecea; }
.note { border: 1px solid #bbb; border-radius: 6px; padding: 0.5rem 1rem; background: #f7f9fc; }
.label { color: #555; font-size: 0.85rem; }
.banner { border: 1px solid #e0a800; border-radius: 6px; padding: 0.75rem 1rem; background: #fff8e1; }
.rule { font-weight: 600; }
#region { position: sticky; top: 0; z-index: 1; background: #fff; padding: 0.5rem 0; }
.filter { display: flex; align-items: center; gap: 0.75rem; flex-wrap: wrap; padding: 0.6rem 1rem;
  border: 1px solid #bbb; border-radius: 6px; background: #f7f9fc; }
.filter label { font-weight: 600; }
.filter select { font: inherit; padding: 0.3rem 0.6rem; border: 1px solid #999; border-radius: 4px; background: #fff; }
"""
# §7: the region filter only hides rows; every number on the page is the one Python wrote.
FILTER_SCRIPT = """
const filter = document.getElementById('region-filter');
filter.addEventListener('change', () => {
  for (const row of document.querySelectorAll('tr[data-region]')) {
    row.hidden = filter.value !== '' && row.dataset.region !== filter.value;
  }
  for (const table of document.querySelectorAll('table')) {
    const rows = [...table.querySelectorAll('tr[data-region]')];
    if (rows.length === 0) continue;
    if (!table.nextElementSibling?.classList.contains('none-in-region')) {
      table.insertAdjacentHTML('afterend', "<p class='none-in-region'>None in this region.</p>");
    }
    table.hidden = rows.every(row => row.hidden);
    table.nextElementSibling.hidden = !table.hidden;
  }
});
"""


@dataclass(frozen=True)
class NoteOutcome:
    """What the report's note slot shows: the checked note, or a banner instead of it."""
    bullets: tuple[str, ...] = ()
    numbers_checked: int = 0
    banner: str | None = None


def hours(value: Fraction) -> str:
    tenths = math.floor(value * 10 + Fraction(1, 2))  # one decimal, halves rounded up
    return f"{tenths // 10}.{tenths % 10}"


def percent(value: Fraction) -> str:
    # §5: rounded down, so a row that's behind can never show "80%".
    return f"{math.floor(value * 100)}%"


def day(value: date, with_year: bool = True) -> str:
    return f"{value.day} {value:%b %Y}" if with_year else f"{value.day} {value:%b}"


def client_name(client_id: str, center_name: str) -> str:
    return f"{client_id} ({center_name})"


def count(n: int, noun: str) -> str:
    return f"{n:,} {noun}" if n == 1 else f"{n:,} {noun}s"


def render(export: Export, cleaned: Cleaned, tables: Tables, outcome: NoteOutcome) -> str:
    weeks = tables.weeks
    last_week = weeks[-1]

    def name_of_center(row):
        return export.center_names[row.center_id]

    def name_of_client(row):
        return client_name(row.client_id, export.center_names[row.center_id])

    def region_of(row):
        return export.center_regions[row.center_id]

    clients_behind = ranked(tables.client_weeks, last_week)
    title = f"Session hours by center · week of {day(last_week)}"
    covers = (
        f"This export covers {len(weeks)} weeks: {day(weeks[0])} – {day(last_week)}. "
        "A week runs Monday to Sunday and is named by its Monday."
    )
    sections = [
        note_slot(outcome),
        region_filter(export.center_regions.values()),
        section("rule", "Falling behind", f"<p class='rule'>{RULE}</p>"),
        section(
            "centers-behind", f"Centers behind in the week of {day(last_week)}",
            behind_table("center", ranked(tables.center_weeks, last_week), name_of_center, region_of,
                         lambda row: []),
        ),
        section(
            "clients-behind", f"Clients behind in the week of {day(last_week)}",
            behind_table("client", clients_behind, name_of_client, region_of, client_markers)
            + (f"<h3>The same clients, week by week</h3>"
               f"{week_grid('client', clients_behind, tables.client_weeks, weeks, name_of_client, region_of)}"
               if clients_behind else ""),
        ),
        all_centers_section(export, tables, name_of_center, region_of),
        data_quality_section(export, cleaned, tables, name_of_client),
    ]
    return (
        f"<!DOCTYPE html><html><head><meta charset='utf-8'><title>{escape(title)}</title>"
        f"<style>{CSS}</style></head><body><h1>{escape(title)}</h1><p class='label'>{escape(covers)}</p>"
        f"{''.join(sections)}<script>{FILTER_SCRIPT}</script></body></html>"
    )


def region_filter(regions) -> str:
    options = "".join(f"<option>{escape(region)}</option>" for region in sorted(set(regions)))
    return (
        "<section id='region'><div class='filter'><label for='region-filter'>Filter by region</label>"
        f"<select id='region-filter' autocomplete='off'><option value=''>All regions</option>{options}</select>"
        "<span class='label'>Narrows the tables below. The note and data quality always cover all regions.</span>"
        "</div></section>"
    )


def note_slot(outcome: NoteOutcome) -> str:
    if outcome.banner is not None:
        return section("note", "Weekly note", f"<div class='banner'>{escape(outcome.banner)}</div>")
    bullets = "".join(f"<li>{escape(bullet)}</li>" for bullet in outcome.bullets)
    label = f"AI draft · {outcome.numbers_checked} numbers checked ✓"
    return section("note", "Weekly note", f"<div class='note'><p class='label'>{label}</p><ul>{bullets}</ul></div>")


def behind_table(kind, rows, name_of, region_of, extra_markers) -> str:
    if not rows:
        return f"<p>No {kind} is behind.</p>"
    cells = [
        [name_of(row), *figure_cells(row.figures), " · ".join(extra_markers(row) + over_booked_marker(row.figures))]
        for row in rows
    ]
    return table((kind, *FIGURE_COLUMNS, "markers"), cells, [True] * len(cells), list(map(region_of, rows)))


def week_grid(kind, rows, all_rows, weeks, name_of, region_of) -> str:
    """One row per center or client in `rows`, with its delivered % in each report week and its weeks behind."""
    by_name_and_week = {(name_of(row), row.week): row for row in all_rows}
    cells = [
        [name_of(row), *(week_cell(by_name_and_week.get((name_of(row), week))) for week in weeks),
         f"{row.weeks_behind} of {len(weeks)}"]
        for row in rows
    ]
    headers = (kind, *(day(week, with_year=False) for week in weeks), "weeks behind")
    return f"<p class='label'>{GRID_KEY}</p>{table(headers, cells, [False] * len(cells), list(map(region_of, rows)))}"


def week_cell(row):
    if row is None or row.figures.delivered_pct is None:
        return "–"
    return percent(row.figures.delivered_pct), row.figures.behind


def figure_cells(figures: Figures) -> list[str]:
    return [
        hours(figures.authorized_h), hours(figures.scheduled_h), hours(figures.delivered_h),
        percent(figures.delivered_pct), hours(figures.short_h), hours(figures.not_booked_h),
        hours(figures.booked_not_delivered_h), hours(figures.not_recorded_h),
    ]


def client_markers(row) -> list[str]:
    markers = []
    if row.figures.scheduled_h == 0:
        markers.append("no sessions")
    if row.may_clear:
        markers.append("may clear")
    return markers


def over_booked_marker(figures: Figures) -> list[str]:
    return [f"booked {hours(figures.over_booked_h)} h over authorized"] if figures.over_booked_h > 0 else []


def all_centers_section(export: Export, tables: Tables, name_of_center, region_of) -> str:
    last_week_rows = sorted(
        (row for row in tables.center_weeks if row.week == tables.weeks[-1]), key=name_of_center
    )
    rows = sorted(tables.center_weeks, key=lambda row: (name_of_center(row), row.week))
    hours_cells = [
        [name_of_center(row), day(row.week), hours(row.figures.authorized_h), hours(row.figures.scheduled_h),
         hours(row.figures.delivered_h)]
        for row in rows
    ]
    body = (
        "<h3>Delivered % each week</h3>"
        f"{week_grid('center', last_week_rows, tables.center_weeks, tables.weeks, name_of_center, region_of)}"
        "<h3>Hours each week</h3>"
        + table(('center', 'week', 'authorized', 'scheduled', 'delivered'), hours_cells, [False] * len(rows),
                list(map(region_of, rows)))
    )
    return section("all-centers", "All centers, all weeks", body)


def data_quality_section(export: Export, cleaned: Cleaned, tables: Tables, name_of_client) -> str:
    last_week = tables.weeks[-1]
    set_aside = [entry for entry in cleaned.ledger if entry.kind == SET_ASIDE]
    repeats = [entry for entry in set_aside if entry.reason in REPEATS]
    # Indexed, not filtered, so a reason missing from NOT_COUNTED or CORRECTED stops the run instead of vanishing.
    not_counted = Counter(NOT_COUNTED[entry.reason] for entry in set_aside if entry.reason not in REPEATS)
    corrected = Counter(
        CORRECTED[entry.reason] for entry in repeats + [entry for entry in cleaned.ledger if entry.kind == FIXED]
    )
    not_recorded = sum(1 for session in cleaned.sessions if session.status == "not_recorded")
    not_recorded_h = sum((row.figures.not_recorded_h for row in tables.client_weeks), Fraction(0))
    may_clear = sum(row.may_clear for row in tables.client_weeks if row.week == last_week)
    over_booked = [row for row in tables.client_weeks if row.figures.over_booked_h > 0]

    summary = (
        f"The export has {len(export.sessions):,} rows. {len(cleaned.sessions):,} sessions are counted. "
        f"Of the other {len(set_aside):,} rows, {len(repeats):,} repeat a session already counted and "
        f"{len(set_aside) - len(repeats):,} can't be counted."
    )
    attention = []
    if not_recorded:
        attention.append([
            "No outcome recorded: still \"scheduled\" after the session started",
            f"{not_recorded:,} ({hours(not_recorded_h)} h)",
            f"Counted as not delivered. Once recorded, {count(may_clear, 'client')} behind in the week of "
            f"{day(last_week)} could reach 80% (marked \"may clear\").",
        ])
    if tables.overlap_pairs:
        attention.append([
            "Same client booked at overlapping times", count(tables.overlap_pairs, "pair"),
            f"The overlapping time counts once. Counting it twice would add {hours(tables.overlap_hours)} h "
            "to delivered hours.",
        ])
    if over_booked:
        attention.append([
            "Client booked for more hours than authorized", count(len(over_booked), "client-week"),
            "; ".join(f"{name_of_client(row)}, week of {day(row.week)}: {hours(row.figures.over_booked_h)} h over"
                      for row in over_booked) + ".",
        ])
    body = (
        f"<p>{escape(summary)}</p>"
        + counts_table("Not counted: missing from every hour figure", not_counted)
        + "<h3>Counted, but worth a look</h3>"
        + (table(("issue", "how many", "effect on the report"), attention, [False] * len(attention))
           if attention else "<p>Nothing in this export.</p>")
        + counts_table("Corrected: no effect on the numbers", corrected)
        + f"<details><summary>The {count(len(set_aside), 'row')} not counted, as exported</summary>"
        f"{set_aside_table(set_aside)}</details>"
    )
    return section("data-quality", "Data quality", body)


def counts_table(heading: str, counts: Counter) -> str:
    cells = [[issue, f"{n:,}"] for issue, n in counts.most_common()]
    return f"<h3>{heading}</h3>" + (table(("issue", "how many"), cells, [False] * len(cells)) if cells
                                    else "<p>Nothing in this export.</p>")


def set_aside_table(set_aside) -> str:
    cells = [
        [str(entry.raw_row.line), entry.session_id, entry.reason, ",".join(map(str, entry.raw_row.values.values()))]
        for entry in set_aside
    ]
    return table(("line", "session", "reason", "row as exported"), cells, [False] * len(cells))


def table(headers, rows, highlighted, regions=None) -> str:
    """regions, when given, tags each row with its region for the filter."""
    head = "".join(f"<th>{escape(header)}</th>" for header in headers)
    body = "".join(
        table_row(row, highlight, region)
        for row, highlight, region in zip(rows, highlighted, regions or [None] * len(rows))
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def table_row(cells, highlight: bool, region: str | None) -> str:
    attributes = (" class='behind'" if highlight else "") + (f" data-region='{escape(region)}'" if region else "")
    return f"<tr{attributes}>{''.join(map(table_cell, cells))}</tr>"


def table_cell(value) -> str:
    """A cell is its text, or (text, behind) to shade just that cell."""
    text, behind = value if isinstance(value, tuple) else (value, False)
    return f"<td class='behind'>{escape(text)}</td>" if behind else f"<td>{escape(text)}</td>"


def section(section_id: str, heading: str, body: str) -> str:
    return f"<section id='{section_id}'><h2>{escape(heading)}</h2>{body}</section>"
