# The cards the sample export should produce for the week of 9 Nov 2026, written out by hand (WALKTHROUGH.md §5.1).
from session_report.cards import Card, Cards

CARDS = Cards(
    overall=(
        "week of 9 Nov 2026",
        "1 of 2 centers behind",
        "4 of 5 clients behind",
        "only Alder on track",
        "2 sessions (6.0 h) with no recorded outcome",
        "1 flagged client may clear",
    ),
    centers=(
        Card("Birch", (
            "43% delivered",
            "18.0 h short",
            "2 of 2 weeks behind",
            "13.0 h not booked",
            "5.0 h booked but not delivered",
            "most of the gap not booked",
            "3 clients behind",
            "6.0 h with no recorded outcome",
        )),
    ),
    clients=(
        Card("CL03 (Birch)", ("0% delivered", "8.0 h short", "no sessions in 2 weeks")),
        Card("CL04 (Birch)", ("50% delivered", "5.0 h short", "may clear once outcomes are recorded")),
        Card("CL05 (Birch)", ("64% delivered", "5.0 h short")),
        Card("CL01 (Alder)", ("71% delivered", "4.0 h short")),
    ),
    names=frozenset({
        "Alder", "Birch",
        "CL01 (Alder)", "CL02 (Alder)", "CL03 (Birch)", "CL04 (Birch)", "CL05 (Birch)",
    }),
)
