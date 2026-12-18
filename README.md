# Syllabus Deadline Tracker
Reads syllabus PDFs, extracts deadlines, writes a calendar CSV and emails reminders.

## Run
    pip install -r requirements.txt
    python -m tracker                 # sample syllabi, dry-run email
    python -m pytest

## Your own courses
1. Copy `config.example.json` to `config.json`; set `"folder": "syllabi"` and add your PDFs there.
2. For real email set `"dry_run": false`, fill in SMTP settings, and set the `SMTP_PASSWORD`
   environment variable (Gmail needs an app password).
3. `python -m tracker --config config.json --watch`

## Outputs (`out/dry_run/` or `out/live/`)
`events.csv`, `calendar_import.csv` (Google Calendar import), `needs_attention.csv`, `tracker.log`, `outbox.txt`

## Functionality
- PDF extraction, several date formats; unclear items are kept and flagged "verify"
- Lines with deadline wording but no date, and unreadable pages, are reported
- Reminder once per event; failed email is retried next run
- Optional PDF download by URL with timeout and retry

- Week tables: "X due by the end of the week" is dated to that Sunday; date ranges keep both ends

## Limitations
Syllabi with only week numbers produce no dates (you get a warning). Recall comes first, so expect many "verify" items.
No OCR; one calendar year per config; wrapped table cells and dates like "Week 3" may be missed;
a rescheduled deadline appears as a new event and the old one is kept (see the log).
Always check new syllabi by eye.
