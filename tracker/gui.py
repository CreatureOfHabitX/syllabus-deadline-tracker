"""Demo window: python -m tracker.gui"""
import contextlib, csv, io, json, os, tkinter as tk
from datetime import date
from pathlib import Path
from tkinter import ttk

from .__main__ import run

COLORS = {"Upcoming": "#FFF4CC", "Reminded": "#D8F0D8", "Past": "#E4E4E4"}


def read_csv(path):
    if not Path(path).exists():
        return []
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Syllabus Deadline Tracker")
        self.geometry("1100x640")
        ttk.Style(self).theme_use("clam")
        ttk.Style(self).configure("Treeview", rowheight=26, font=("Segoe UI", 11))
        ttk.Style(self).configure("Treeview.Heading", font=("Segoe UI", 11, "bold"))
        self.out = None
        top = ttk.Frame(self, padding=8)
        top.pack(fill="x")
        self.config_path = tk.StringVar(value="config.json" if Path("config.json").exists() else "config.example.json")
        self.today = tk.StringVar(value=date.today().isoformat())
        self.hide_past = tk.BooleanVar(value=False)
        for text, var, width in (("Config", self.config_path, 22), ("Today", self.today, 12)):
            ttk.Label(top, text=text).pack(side="left", padx=(8, 2))
            ttk.Entry(top, textvariable=var, width=width).pack(side="left")
        for text, command in (("Run tracker", self.run_tracker), ("Reset demo", self.reset),
                              ("Open output folder", self.open_folder)):
            ttk.Button(top, text=text, command=command).pack(side="left", padx=6)
        ttk.Checkbutton(top, text="Hide past", variable=self.hide_past, command=self.show).pack(side="left")
        self.status = tk.Label(self, anchor="w", font=("Segoe UI", 12, "bold"), padx=10, pady=4,
                               text="Click “Run tracker”.")
        self.status.pack(fill="x")
        tabs = ttk.Notebook(self)
        tabs.pack(fill="both", expand=True, padx=8, pady=8)
        self.events = self.table(tabs, "Events", ("date", "course", "type", "title", "state", "check"),
                                 (100, 170, 100, 520, 90, 70))
        self.issues = self.table(tabs, "Needs attention", ("course", "reason", "line"), (170, 330, 560))
        self.email = self.textbox(tabs, "Reminder email")
        self.messages = self.textbox(tabs, "Run output")

    def table(self, tabs, name, columns, widths):
        frame = ttk.Frame(tabs)
        tabs.add(frame, text=name)
        tree = ttk.Treeview(frame, columns=columns, show="headings")
        for column, width in zip(columns, widths):
            tree.heading(column, text=column.replace("_", " ").title())
            tree.column(column, width=width, anchor="w")
        scroll = ttk.Scrollbar(frame, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(fill="both", expand=True)
        for state, color in COLORS.items():
            tree.tag_configure(state, background=color)
        return tree

    def textbox(self, tabs, name):
        frame = ttk.Frame(tabs)
        tabs.add(frame, text=name)
        box = tk.Text(frame, font=("Consolas", 12), wrap="word")
        box.pack(fill="both", expand=True)
        return box

    def set_status(self, text, color="#14213D"):
        self.status.config(text=text, fg=color)

    def run_tracker(self):
        try:
            config = json.loads(Path(self.config_path.get()).read_text(encoding="utf-8"))
            today = date.fromisoformat(self.today.get().strip())
        except (OSError, ValueError) as error:
            return self.set_status(f"Cannot start: {error}", "#B00020")
        out = Path(config.get("output", "out")) / ("dry_run" if config.get("email", {}).get("dry_run", True) else "live")
        (out / "outbox.txt").unlink(missing_ok=True)
        buffer = io.StringIO()
        try:
            with contextlib.redirect_stdout(buffer):
                self.out, summary = run(config, today)
        except Exception as error:
            return self.set_status(f"Run failed: {error!r}", "#B00020")
        text = buffer.getvalue()
        warnings = [l for l in text.splitlines() if l.startswith(("WARNING", "EMAIL FAILED"))]
        self.set_status(summary + ("   |   " + "  ".join(warnings) if warnings else ""),
                        "#B45309" if warnings else "#14213D")
        self.messages.delete("1.0", "end")
        self.messages.insert("end", text)
        self.show()

    def show(self):
        if not self.out:
            return
        for tree in (self.events, self.issues):
            tree.delete(*tree.get_children())
        for row in read_csv(self.out / "events.csv"):
            if self.hide_past.get() and row["state"] == "Past":
                continue
            self.events.insert("", "end", tags=(row["state"],), values=(
                row["date"], row["course"], row["type"], row["title"], row["state"],
                "⚠ verify" if row["needs_review"] else ""))
        for row in read_csv(self.out / "needs_attention.csv"):
            self.issues.insert("", "end", values=(row["course"], row["reason"], row["line"]))
        outbox = self.out / "outbox.txt"
        self.email.delete("1.0", "end")
        self.email.insert("end", outbox.read_text(encoding="utf-8") if outbox.exists()
                          else "No email this run: nothing new is due soon.\n(Reminders are sent once per event.)")

    def reset(self):
        out = self.out or Path("out") / "dry_run"
        for name in ("events.csv", "outbox.txt"):
            (out / name).unlink(missing_ok=True)
        self.set_status("Demo reset: saved reminder states cleared. Click “Run tracker”.")

    def open_folder(self):
        if self.out and hasattr(os, "startfile"):
            os.startfile(self.out)
        else:
            self.set_status(f"Output folder: {self.out or 'run the tracker first'}")


if __name__ == "__main__":
    App().mainloop()
