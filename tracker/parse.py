"""PDF text -> events. Tuned for recall: when in doubt, keep the date and flag it."""
import re
from dataclasses import dataclass
from datetime import date, timedelta
from enum import Enum

import pdfplumber

Kind = Enum("Kind", "Exam Quiz Project Assignment Other")

KEYWORDS = [
    (Kind.Exam, r"exams?|midterms?|finals? exam|test"),
    (Kind.Quiz, r"quiz(zes)?"),
    (Kind.Project, r"projects?|presentations?|proposal|demo"),
    (Kind.Assignment, r"assignments?|homework|hw ?\d*|labs?|paper|essay|report|due|submit\w*|deadline"),
]
MONTH = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?"
DATE = re.compile(
    rf"\b(?:(?P<iso>\d{{4}}-\d{{1,2}}-\d{{1,2}})"
    rf"|(?P<m>\d{{1,2}})/(?P<d>\d{{1,2}})(?:/(?P<y>\d{{4}}|\d{{2}}))?"
    rf"|(?P<mon>{MONTH}) ?(?P<day>\d{{1,2}})(?:st|nd|rd|th)?(?!\d)(?:,? (?P<year>\d{{4}}))?"
    rf"|(?P<day2>\d{{1,2}})(?:st|nd|rd|th)? (?P<mon2>{MONTH})(?![a-z])(?!\.? ?\d)(?:,? (?P<year2>\d{{4}}))?)",
    re.IGNORECASE)
RANGE = re.compile(r"\s?[–—-]\s?(\d{1,2})(?![\d/])")
WEEK_ROW = re.compile(rf"(?m)^(?=\d{{1,2}} {MONTH} ?\d)", re.IGNORECASE)
END_OF_WEEK = re.compile(r"((?:[A-Z][\w-]* )+)due by the end of the week")
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


@dataclass(frozen=True)
class Event:
    course: str
    date: date
    kind: Kind
    title: str
    review: bool  # True = a human should double-check this one


@dataclass(frozen=True)
class Issue:
    course: str
    line: str
    reason: str


def classify(text):
    for kind, pattern in KEYWORDS:
        if re.search(rf"\b(?:{pattern})\b", text, re.IGNORECASE):
            return kind
    return Kind.Other


def to_date(m, default_year):
    if m["iso"]:
        return date(*map(int, m["iso"].split("-")))
    if m["m"]:
        year = int(m["y"] or default_year)
        return date(year + 2000 if year < 100 else year, int(m["m"]), int(m["d"]))
    name = (m["mon"] or m["mon2"])[:3].lower()
    year = int(m["year"] or m["year2"] or default_year)
    return date(year, MONTHS.index(name) + 1, int(m["day"] or m["day2"]))


def parse_line(course, line, year):
    """Return (events, issues) for one line. Every date on the line becomes an event."""
    line = " ".join(line.split())
    events, issues = [], []
    matches = list(DATE.finditer(line))
    kind = classify(line)
    title = re.sub(rf"^(?:(?:{DATE.pattern})[†,]? *)+", "", line, flags=re.I).strip(" -:|,.") or line
    for m in matches:
        try:
            events.append(Event(course, to_date(m, year), kind, title, kind is Kind.Other))
            tail = RANGE.match(line, m.end()) if m["mon"] else None
            if tail:  # "Dec. 15–21": keep the last day too
                end = events[-1].date.replace(day=int(tail[1]))
                events.append(Event(course, end, kind, title, True))
        except ValueError:
            issues.append(Issue(course, line, f"impossible date: {m[0]}"))
    if not matches and kind is not Kind.Other:
        issues.append(Issue(course, line, "deadline wording but no readable date"))
    return events, issues


def week_deadlines(course, text, year):
    """Week tables: 'X due by the end of the week' -> that week's Sunday."""
    events = []
    for block in WEEK_ROW.split(text):
        first = DATE.search(block)
        for name in END_OF_WEEK.findall(" ".join(block.split())):
            if first:
                day = to_date(first, year)
                sunday = day + timedelta(days=6 - day.weekday())
                events.append(Event(course, sunday, classify(name), f"{name.strip()} (end of week)", True))
    return events


def parse_pdf(path, year):
    course, events, issues = path.stem, [], []
    lines = []
    try:
        with pdfplumber.open(path) as pdf:
            for number, page in enumerate(pdf.pages, 1):
                text = page.extract_text(x_tolerance=1.5) or ""
                if not text.strip():
                    issues.append(Issue(course, f"page {number}", "NO TEXT (scanned?) - check by hand"))
                lines += text.splitlines()
                for line in text.splitlines():
                    found, bad = parse_line(course, line, year)
                    events += found
                    issues += bad
    except Exception as error:  # one broken file must not stop the others
        issues.append(Issue(course, path.name, f"COULD NOT READ PDF: {error!r}"))
    events += week_deadlines(course, "\n".join(lines), year)
    if not events:
        issues.insert(0, Issue(course, "whole file", "NO DATED DEADLINES FOUND - check Brightspace"))
    return events, issues
