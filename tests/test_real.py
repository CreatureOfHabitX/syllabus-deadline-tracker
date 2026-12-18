"""Hand-checked deadlines for my own syllabi. Skipped when the private PDFs are absent."""
from datetime import date
from pathlib import Path

import pytest
from tracker.parse import parse_pdf

EXPECTED = {
    "CSCI499_Capstone": "9/20 10/4 11/8 12/7 12/9 12/14 12/21",
    "CSCI435_Databases": "9/28 10/5 10/13 11/2 11/9 11/23 12/7 12/21",
    "CSCI395_Automation": "9/16 9/23 10/2 10/28 12/14",
}


@pytest.mark.parametrize("course", EXPECTED)
def test_no_missed_deadlines(course):
    path = Path("syllabi") / f"{course}.pdf"
    if not path.exists():
        pytest.skip("private syllabus not present")
    wanted = {date(2026, *map(int, d.split("/"))) for d in EXPECTED[course].split()}
    found = {e.date for e in parse_pdf(path, 2026)[0]}
    assert not wanted - found
