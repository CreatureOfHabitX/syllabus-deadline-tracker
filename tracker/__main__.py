"""Run: python -m tracker --config config.json"""
import argparse, csv, json, logging, os, smtplib, time
from collections import Counter
from datetime import date, timedelta
from email.message import EmailMessage
from pathlib import Path

import requests

from .parse import parse_pdf

FIELDS = ["course", "date", "type", "title", "needs_review", "state"]
# Finite state machine: (state, action) -> next state. Anything else is invalid.
TRANSITIONS = {("Upcoming", "remind"): "Reminded",
               ("Upcoming", "expire"): "Past",
               ("Reminded", "expire"): "Past"}
log = logging.getLogger("tracker")


def apply(state, action):
    if (state, action) not in TRANSITIONS:
        raise ValueError(f"invalid transition: {action} from {state}")
    return TRANSITIONS[state, action]


def fetch(url, folder, tries=3, wait=5):
    """Download a PDF. Retry server errors and timeouts; skip client errors."""
    for attempt in range(1, tries + 1):
        try:
            response = requests.get(url, timeout=15)
            if response.status_code < 400:
                if not response.content.startswith(b"%PDF"):
                    return log.error("not a PDF (login page?): %s", url)
                name = url.split("?")[0].rstrip("/").split("/")[-1]
                (folder / (Path(name).stem + ".pdf")).write_bytes(response.content)
                return log.info("downloaded %s", url)
            if response.status_code < 500:
                return log.error("HTTP %s, skipping %s", response.status_code, url)
            log.warning("HTTP %s (try %s): %s", response.status_code, attempt, url)
        except requests.RequestException as error:
            log.warning("request failed (try %s): %s", attempt, error)
        if attempt < tries:
            time.sleep(wait)
    log.error("gave up on %s", url)


def load(path):
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8") as f:
        return {(r["course"], r["date"], r["title"]): r for r in csv.DictReader(f)}


def merge(old, events):
    """Keep reminder state across runs. Never silently drop a saved event."""
    merged = dict(old)
    for e in events:
        key = (e.course, e.date.isoformat(), e.title)
        merged.setdefault(key, dict(zip(FIELDS, [
            *key[:2], e.kind.name, e.title, "yes" if e.review else "", "Upcoming"])))
    found = {(e.course, e.date.isoformat(), e.title) for e in events}
    for key in old.keys() - found:
        log.warning("saved event no longer in any syllabus (moved?): %s", key)
    return merged


def write_csv(path, fields, rows):
    with path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fields)
        writer.writeheader()
        writer.writerows(rows)


def build_email(due, config):
    message = EmailMessage()
    message["Subject"] = f"{len(due)} deadline(s) coming up"
    message["From"] = config.get("from", "tracker@example.com")
    message["To"] = config.get("to", "student@example.com")
    counts = Counter(r["type"] for r in due)
    lines = [f"{r['date']}  {r['course']}: {r['title']} [{r['type']}]"
             + ("  (please verify)" if r["needs_review"] else "") for r in due]
    message.set_content("\n".join(lines) + "\n\nSummary: "
                        + ", ".join(f"{n} {kind}" for kind, n in counts.items()))
    return message


def send(message, config, out):
    if config.get("dry_run", True):
        text = f"Subject: {message['Subject']}\n\n{message.get_content()}"
        (out / "outbox.txt").write_text(text, encoding="utf-8")
        print("\n--- DRY RUN EMAIL ---\n" + text)
        return
    with smtplib.SMTP(config["host"], config.get("port", 587), timeout=20) as smtp:
        smtp.starttls()
        smtp.login(config["user"], os.environ["SMTP_PASSWORD"])
        smtp.send_message(message)


def run(config, today):
    dry_run = config.get("email", {}).get("dry_run", True)
    # Dry runs keep separate state, so practicing never suppresses a real reminder.
    out = Path(config.get("output", "out")) / ("dry_run" if dry_run else "live")
    folder = Path(config.get("folder", "sample_syllabi"))
    out.mkdir(parents=True, exist_ok=True)
    folder.mkdir(parents=True, exist_ok=True)
    handler = logging.FileHandler(out / "tracker.log")
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    log.addHandler(handler)
    try:
        for url in config.get("urls", []):
            fetch(url, folder)
        events, issues = [], []
        pdfs = sorted(p for p in folder.iterdir() if p.suffix.lower() == ".pdf")
        for path in pdfs:
            found, bad = parse_pdf(path, config.get("year", today.year))
            events += found
            issues += bad
        for issue in issues:
            if issue.reason.startswith(("NO ", "COULD NOT")):
                print(f"WARNING {issue.course}: {issue.reason}")
        rows = merge(load(out / "events.csv"), events)
        horizon = today + timedelta(days=config.get("remind_days", 7))
        due = []
        for row in sorted(rows.values(), key=lambda r: r["date"]):
            day = date.fromisoformat(row["date"])
            if day < today and row["state"] != "Past":
                row["state"] = apply(row["state"], "expire")
            elif today <= day <= horizon and row["state"] == "Upcoming":
                due.append(row)
        if due:
            try:
                send(build_email(due, config.get("email", {})), config.get("email", {}), out)
                for row in due:
                    row["state"] = apply(row["state"], "remind")
            except (OSError, smtplib.SMTPException, KeyError) as error:
                log.error("email failed, will retry next run: %r", error)
                print(f"EMAIL FAILED: {error!r}")
        ordered = sorted(rows.values(), key=lambda r: (r["date"], r["course"]))
        write_csv(out / "events.csv", FIELDS, ordered)
        write_csv(out / "calendar_import.csv",
                  ["Subject", "Start Date", "All Day Event", "Description"],
                  [{"Subject": f"{r['course']}: {r['title']}",
                    "Start Date": date.fromisoformat(r["date"]).strftime("%m/%d/%Y"),
                    "All Day Event": "True",
                    "Description": r["type"] + (" (verify)" if r["needs_review"] else "")}
                   for r in ordered])
        write_csv(out / "needs_attention.csv", ["course", "line", "reason"], [vars(i) for i in issues])
        review = sum(bool(r["needs_review"]) for r in ordered)
        summary = (f"{len(pdfs)} PDFs, {len(ordered)} events ({review} to verify), "
                   f"{len(issues)} lines need attention, {len(due)} due soon")
        log.info(summary)
        print(summary + f"\nOutput in {out}/")
        return out, summary
    finally:
        log.removeHandler(handler)
        handler.close()


def main():
    parser = argparse.ArgumentParser(description="Syllabus Deadline Tracker")
    parser.add_argument("--config", default="config.example.json")
    parser.add_argument("--today", type=date.fromisoformat, help="simulate a date (demos/tests)")
    parser.add_argument("--watch", action="store_true", help="re-run every 24 hours")
    args = parser.parse_args()
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(message)s")
    logging.getLogger().handlers[0].setLevel(logging.WARNING)
    log.setLevel(logging.INFO)
    while True:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        run(config, args.today or date.today())
        if not args.watch:
            break
        time.sleep(24 * 60 * 60)


if __name__ == "__main__":
    main()
