"""Creates the made-up demo syllabi (needs: pip install reportlab)."""
from reportlab.pdfgen import canvas
SAMPLES = {
    "CSCI499_sample": ["Course Schedule", "2026-12-15  Project presentation",
        "Dec 17: Practicum report due", "12/21 Final Exam", "Office hours moved to December 16",
        "Peer review due next class", "Nov 5  Midterm 1"],
    "MATH_sample": ["Tentative Schedule", "Homework 9 due Tuesday, December 15th",
        "Quiz 6 - 12/18", "16 December  Problem set", "Final exam date TBA"],
}
for name, lines in SAMPLES.items():
    pdf = canvas.Canvas(f"sample_syllabi/{name}.pdf")
    for i, line in enumerate(lines):
        pdf.drawString(72, 750 - 22 * i, line)
    pdf.save()
