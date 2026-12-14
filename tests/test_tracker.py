from datetime import date
from unittest.mock import patch

import pytest
from tracker.__main__ import apply, fetch, run
from tracker.parse import Kind, parse_line


@pytest.mark.parametrize("text", ["2026-11-05 Exam", "11/5 Exam", "11/05/26 Exam",
                                  "Nov 5th Exam", "Thursday, November 5, 2026 Exam", "5 November Exam"])
def test_date_formats(text):
    (event,), issues = parse_line("c", text, 2026)
    assert (event.date, event.kind, issues) == (date(2026, 11, 5), Kind.Exam, [])


def test_unknown_type_is_kept_and_flagged():
    (event,), _ = parse_line("c", "Dec 2 Chapter 7", 2026)
    assert event.review


def test_problems_are_reported():
    assert parse_line("c", "Quiz 13/45", 2026)[1]
    assert parse_line("c", "Final exam TBA", 2026)[1]


def test_invalid_transition():
    with pytest.raises(ValueError):
        apply("Past", "remind")


def config(tmp_path, **email):
    return {"folder": str(tmp_path / "in"), "output": str(tmp_path / "out"),
            "email": email}


def fake_pdfs(tmp_path, lines):
    (tmp_path / "in").mkdir()
    (tmp_path / "in" / "c.pdf").write_bytes(b"%PDF")
    events = [e for line in lines for e in parse_line("c", line, 2026)[0]]
    return patch("tracker.__main__.parse_pdf", return_value=(events, []))


def test_reminds_once_without_duplicates(tmp_path):
    with fake_pdfs(tmp_path, ["12/15 Quiz", "12/15 Quiz"]), patch("tracker.__main__.send") as send:
        run(config(tmp_path), date(2026, 12, 14))
        run(config(tmp_path), date(2026, 12, 14))
    assert send.call_count == 1
    assert (tmp_path / "out/dry_run/events.csv").read_text().count("Quiz,Quiz") == 1


def test_failed_email_stays_upcoming(tmp_path):
    with fake_pdfs(tmp_path, ["12/15 Quiz"]), patch("tracker.__main__.send", side_effect=OSError):
        run(config(tmp_path), date(2026, 12, 14))
    assert "Upcoming" in (tmp_path / "out/dry_run/events.csv").read_text()


@pytest.mark.parametrize("status,calls", [(404, 1), (503, 3)])
def test_http_errors(tmp_path, status, calls):
    with patch("tracker.__main__.requests.get") as get:
        get.return_value.status_code = status
        fetch("http://x/a.pdf", tmp_path, wait=0)
    assert get.call_count == calls
