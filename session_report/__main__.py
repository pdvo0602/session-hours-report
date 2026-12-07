import argparse
import sys
from pathlib import Path

from session_report.clean import clean
from session_report.load import ExportError, load
from session_report.report import NoteOutcome, render
from session_report.tables import build_tables


def main(argv=None) -> None:
    parser = argparse.ArgumentParser(prog="python -m session_report", description="Build the session hours report.")
    parser.add_argument("--data", default="data", help="folder with the five export CSVs")
    parser.add_argument("--out", default="out", help="folder to write report.html to")
    args = parser.parse_args(argv)
    try:
        export = load(args.data)
        cleaned = clean(export)
    except ExportError as error:
        sys.exit(f"Stopped: {error}")
    tables = build_tables(export, cleaned)
    outcome = NoteOutcome(banner="AI note not run")
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.html").write_text(render(export, cleaned, tables, outcome), encoding="utf-8")
    print(f"Wrote {out / 'report.html'}")


if __name__ == "__main__":
    main()
