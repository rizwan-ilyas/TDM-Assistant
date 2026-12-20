"""Generate FICTIONAL laboratory reports for testing the report upload.

Run from the repository root:

    .venv/bin/python samples/make_sample_reports.py

Output goes to samples/lab_reports/. All names, IDs and results
are invented. Do not replace them with real patient data.
"""

from __future__ import annotations

import io
import random
from pathlib import Path

from PIL import Image, ImageDraw, ImageFilter, ImageFont

OUT_DIR = Path(__file__).parent / "lab_reports"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")

WATERMARK = "FICTIONAL TEST REPORT - NOT A REAL PATIENT"


# --------------------------------------------------
# REPORT CONTENT
# --------------------------------------------------

def header(lab, patient, collected, reported):
    return [
        ("title", lab),
        ("small", "Department of Clinical Chemistry  |  Lahore (fictional)"),
        ("rule", ""),
        ("text", f"Patient ID: {patient}        Age/Sex: 65 Y / Male"),
        ("text", "Referred by: Dr. Demo Physician (fictional)"),
        ("text", f"Sample collected: {collected}"),
        ("text", f"Reported: {reported}"),
        ("rule", ""),
        ("head", f"{'Test':<26}{'Result':<10}{'Unit':<10}{'Reference'}"),
    ]


def row(test, result, unit, reference):
    return ("row", f"{test:<26}{result:<10}{unit:<10}{reference}")


FOOTER = [
    ("rule", ""),
    ("small", "Results relate only to the sample received."),
    ("small", WATERMARK),
]

REPORTS = {
    # 1. Standard report: everything in the form's default units.
    "report_01_standard": header(
        "CITY DIAGNOSTIC LAB", "DEMO-001",
        "18/12/2026 18:30", "18/12/2026 21:10",
    ) + [
        row("Serum Digoxin", "0.8", "ng/mL", "0.5 - 2.0"),
        row("Potassium", "3.4 L", "mmol/L", "3.5 - 5.1"),
        row("Magnesium", "0.7", "mmol/L", "0.7 - 1.0"),
        row("Creatinine", "1.2", "mg/dL", "0.6 - 1.3"),
        row("Calcium", "2.3", "mmol/L", "2.2 - 2.6"),
    ] + FOOTER,

    # 2. Alternative units the form supports.
    "report_02_alternative_units": header(
        "GREEN VALLEY LABORATORIES", "DEMO-002",
        "19-Dec-2026 07:45 AM", "19-Dec-2026 11:20 AM",
    ) + [
        row("Digoxin level", "1.1", "µg/L", "0.5 - 2.0"),
        row("K+", "4.6", "mEq/L", "3.5 - 5.1"),
        row("Magnesium", "1.9", "mg/dL", "1.7 - 2.4"),
        row("Creatinine", "106", "µmol/L", "62 - 115"),
        row("Calcium", "9.2", "mg/dL", "8.6 - 10.3"),
    ] + FOOTER,

    # 3. Tricky lines the extractor must skip or warn about.
    "report_03_edge_cases": header(
        "RIVERSIDE HOSPITAL LAB", "DEMO-003",
        "2026-12-17 09:15", "2026-12-17 13:40",
    ) + [
        ("text", "Current medication: Digoxin 0.125 mg once daily"),
        row("Digoxin", "1.4", "nmol/L", "0.6 - 1.3"),
        row("Creatinine clearance", "48", "mL/min", "> 90"),
        row("Creatinine", "1.6 H", "mg/dL", "0.6 - 1.3"),
        row("Ionised calcium", "1.10", "mmol/L", "1.12 - 1.32"),
        row("Calcium", "2.15 L", "mmol/L", "2.2 - 2.6"),
        row("Potassium", "5.6 H", "mmol/L", "3.5 - 5.1"),
        row("Magnesium", "1.2", "mEq/L", "1.4 - 2.0"),
    ] + FOOTER,

    # 4. Below the assay's detection limit.
    "report_04_below_detection": header(
        "CITY DIAGNOSTIC LAB", "DEMO-004",
        "16/12/2026 08:05", "16/12/2026 12:00",
    ) + [
        row("Serum Digoxin", "<0.2", "ng/mL", "0.5 - 2.0"),
        row("Potassium", "4.1", "mmol/L", "3.5 - 5.1"),
        row("Creatinine", "0.9", "mg/dL", "0.6 - 1.3"),
    ] + FOOTER,
}


# --------------------------------------------------
# PAKISTANI-STYLE LAYOUTS (unbranded, invented lab names)
# --------------------------------------------------
# Common features: MR / lab numbers, "Collected On / Reported On"
# with 12-hour times, grouped panels such as Serum Electrolytes and
# Renal Function Tests, H/L flags, the unit printed AFTER the
# reference range, and an interpretation footer.

def pk_header(lab, mr_no, lab_no, registered, collected, reported):
    return [
        ("title", lab),
        ("small", "Main Boulevard, Gulberg, Lahore (fictional)  |  UAN 000-000-000"),
        ("rule", ""),
        ("text", f"Patient Name : Demo Patient (fictional)   MR No : {mr_no}"),
        ("text", f"Age / Gender : 67 Year(s) / Female        Lab No: {lab_no}"),
        ("text", "Consultant   : Dr. Demo Cardiologist (fictional)"),
        ("text", f"Registered On: {registered}"),
        ("text", f"Collected On : {collected}"),
        ("text", f"Reported On  : {reported}"),
        ("rule", ""),
    ]


def pk_columns():
    return ("head", f"{'Test Name':<24}{'Result':<9}{'Normal Range':<16}{'Unit'}")


def pk_row(test, result, normal, unit):
    return ("row", f"{test:<24}{result:<9}{normal:<16}{unit}")


PK_FOOTER = [
    ("rule", ""),
    ("small", "Lab reports should be interpreted by a physician in correlation"),
    ("small", "with clinical findings. Electronically verified report."),
    ("small", WATERMARK),
]

REPORTS.update({
    # 8. Panels, unit after the range, 12-hour PM time.
    "report_08_pk_panels": pk_header(
        "INDUS VALLEY DIAGNOSTICS", "MR-2026-004512", "2612-18-0042",
        "18-Dec-2026 05:10 PM", "18-Dec-2026 06:45 PM",
        "18-Dec-2026 09:30 PM",
    ) + [
        ("section", "SERUM ELECTROLYTES"),
        pk_columns(),
        pk_row("Sodium", "138", "135 - 145", "mmol/L"),
        pk_row("Potassium", "3.2 L", "3.5 - 5.1", "mmol/L"),
        pk_row("Chloride", "101", "98 - 107", "mmol/L"),
        pk_row("Bicarbonate (HCO3)", "24", "22 - 29", "mmol/L"),
        ("section", "RENAL FUNCTION TESTS (RFTs)"),
        pk_columns(),
        pk_row("Urea", "52 H", "15 - 45", "mg/dL"),
        pk_row("Creatinine", "1.4 H", "0.5 - 1.1", "mg/dl"),
        pk_row("BUN/Creatinine Ratio", "17", "10 - 20", ""),
        pk_row("eGFR", "38", "> 60", "mL/min/1.73m2"),
        ("section", "SPECIAL CHEMISTRY"),
        pk_columns(),
        pk_row("Serum Digoxin", "1.3", "0.8 - 2.0", "ng/mL"),
        pk_row("Serum Calcium", "9.4", "8.6 - 10.2", "mg/dL"),
        pk_row("Serum Magnesium", "2.1", "1.6 - 2.6", "mg/dL"),
    ] + PK_FOOTER,

    # 9. Hospital-lab style: SI units, digoxin on its own panel.
    "report_09_pk_hospital_si": pk_header(
        "CRESCENT HOSPITAL LABORATORY", "MR-77-310992", "CH-26-55821",
        "19/12/2026 07:02 AM", "19/12/2026 07:20 AM",
        "19/12/2026 01:15 PM",
    ) + [
        ("section", "THERAPEUTIC DRUG MONITORING"),
        pk_columns(),
        pk_row("Digoxin, Serum", "0.6", "0.5 - 2.0", "ug/L"),
        ("text", "Sample type: Serum. Time since last dose: as per request form."),
        ("section", "BIOCHEMISTRY"),
        pk_columns(),
        pk_row("Creatinine", "124 H", "45 - 90", "umol/L"),
        pk_row("Potassium", "4.4", "3.5 - 5.1", "mmol/L"),
        pk_row("Calcium (Total)", "2.31", "2.15 - 2.55", "mmol/L"),
        pk_row("Calcium (Ionized)", "1.18", "1.12 - 1.32", "mmol/L"),
        pk_row("Magnesium", "0.78", "0.66 - 1.07", "mmol/L"),
    ] + PK_FOOTER,

    # 10. Collection-centre style: digoxin out of range, urine panel too.
    "report_10_pk_collection_centre": pk_header(
        "SAHIL MEDICAL LABS", "MR-0091-2231", "SML-261216-118",
        "16-12-2026 10:30 AM", "16-12-2026 11:05 AM",
        "16-12-2026 06:40 PM",
    ) + [
        ("section", "SERUM DIGOXIN LEVEL"),
        pk_columns(),
        pk_row("Digoxin", "2.4 H", "0.8 - 2.0", "ng/mL"),
        ("section", "URINE ELECTROLYTES (SPOT)"),
        pk_columns(),
        pk_row("Urine Potassium", "38", "", "mmol/L"),
        pk_row("Urine Creatinine", "92", "", "mg/dL"),
        ("section", "SERUM ELECTROLYTES"),
        pk_columns(),
        pk_row("Sodium", "131 L", "135 - 145", "mEq/L"),
        pk_row("Potassium", "5.4 H", "3.5 - 5.1", "mEq/L"),
        ("section", "RENAL PROFILE"),
        pk_columns(),
        pk_row("Serum Creatinine", "1.9 H", "0.6 - 1.2", "mg/dL"),
    ] + PK_FOOTER,
})


# --------------------------------------------------
# TEXT PDF (selectable text, read locally)
# --------------------------------------------------

def write_text_pdf(lines, path):
    """Hand-built PDF with a real text layer (Courier, WinAnsi)."""

    sizes = {"title": 16, "section": 11, "head": 10, "row": 10, "text": 10, "small": 8}
    ops = ["BT", "40 790 Td"]

    for kind, text in lines:
        if kind == "rule":
            text = "-" * 78
            size = 8
        else:
            size = sizes[kind]

        font = "/F2" if kind in ("title", "section", "head") else "/F1"
        escaped = text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")
        ops.append(f"{font} {size} Tf ({escaped}) Tj 0 -{size + 8} Td")

    ops.append("ET")
    stream = "\n".join(ops).encode("cp1252")

    font = (
        b"<< /Type /Font /Subtype /Type1 /BaseFont /%s "
        b"/Encoding /WinAnsiEncoding >>"
    )
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
        b"/Resources << /Font << /F1 5 0 R /F2 6 0 R >> >> /Contents 4 0 R >>",
        b"<< /Length %d >>\nstream\n" % len(stream) + stream + b"\nendstream",
        font % b"Courier",
        font % b"Courier-Bold",
    ]

    out = io.BytesIO()
    out.write(b"%PDF-1.4\n")
    offsets = []

    for number, body in enumerate(objects, start=1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n" % number + body + b"\nendobj\n")

    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))

    for offset in offsets:
        out.write(b"%010d 00000 n \n" % offset)

    out.write(
        b"trailer\n<< /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF\n"
        % (len(objects) + 1, xref)
    )
    path.write_bytes(out.getvalue())


# --------------------------------------------------
# PICTURES (need the Groq vision model)
# --------------------------------------------------

def render_image(lines, width=1240):
    mono = ImageFont.truetype(str(FONT_DIR / "DejaVuSansMono.ttf"), 22)
    bold = ImageFont.truetype(str(FONT_DIR / "DejaVuSansMono-Bold.ttf"), 22)
    title = ImageFont.truetype(str(FONT_DIR / "DejaVuSans-Bold.ttf"), 38)
    small = ImageFont.truetype(str(FONT_DIR / "DejaVuSans.ttf"), 17)

    height = 120 + sum({"title": 60, "section": 44}.get(k, 38) for k, _ in lines)
    image = Image.new("RGB", (width, height), "white")
    draw = ImageDraw.Draw(image)
    y = 60

    for kind, text in lines:
        if kind == "title":
            draw.text((60, y), text, font=title, fill="#0F4C81")
            y += 60
        elif kind == "rule":
            draw.line((60, y + 14, width - 60, y + 14), fill="#888888", width=2)
            y += 38
        elif kind == "section":
            draw.text((60, y + 6), text, font=bold, fill="#0F4C81")
            y += 44
        elif kind == "head":
            draw.rectangle((55, y - 4, width - 55, y + 30), fill="#E8EEF5")
            draw.text((60, y), text, font=bold, fill="black")
            y += 38
        elif kind == "small":
            draw.text((60, y), text, font=small, fill="#555555")
            y += 38
        else:
            draw.text((60, y), text, font=mono, fill="black")
            y += 38

    return image


def make_photo(image):
    """Make a clean render look like a phone photo of paper."""

    rng = random.Random(7)
    paper = image.convert("RGB")
    paper = paper.rotate(-2.5, expand=True, fillcolor="#6B5B4B", resample=Image.BICUBIC)

    canvas = Image.new("RGB", (paper.width + 160, paper.height + 160), "#6B5B4B")
    canvas.paste(paper, (80, 80))

    shade = Image.new("L", canvas.size, 0)
    draw = ImageDraw.Draw(shade)

    for x in range(canvas.width):
        draw.line((x, 0, x, canvas.height), fill=int(55 * x / canvas.width))

    dark = Image.new("RGB", canvas.size, "black")
    canvas = Image.composite(dark, canvas, shade)

    pixels = canvas.load()

    for _ in range(canvas.width * canvas.height // 40):
        x = rng.randrange(canvas.width)
        y = rng.randrange(canvas.height)
        n = rng.randint(-18, 18)
        pixels[x, y] = tuple(max(0, min(255, c + n)) for c in pixels[x, y])

    return canvas.filter(ImageFilter.GaussianBlur(0.6))


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    for name, lines in REPORTS.items():
        write_text_pdf(lines, OUT_DIR / f"{name}.pdf")

    # Pictures and a scanned PDF of the first two reports.
    standard = render_image(REPORTS["report_01_standard"])
    alternative = render_image(REPORTS["report_02_alternative_units"])

    standard.save(OUT_DIR / "report_05_screenshot.png")
    make_photo(alternative).save(OUT_DIR / "report_06_phone_photo.jpg", quality=82)
    standard.save(OUT_DIR / "report_07_scanned_no_text.pdf", resolution=150)

    # Pakistani-style pictures: a phone photo and a WhatsApp-style
    # heavily compressed, downscaled forward.
    panels = render_image(REPORTS["report_08_pk_panels"])
    make_photo(panels).save(OUT_DIR / "report_11_pk_phone_photo.jpg", quality=80)

    hospital = render_image(REPORTS["report_09_pk_hospital_si"])
    hospital.thumbnail((800, 1600))
    hospital.save(OUT_DIR / "report_12_pk_whatsapp_forward.jpg", quality=55)

    for path in sorted(OUT_DIR.iterdir()):
        print(f"{path.name:36} {path.stat().st_size:>8,} bytes")


if __name__ == "__main__":
    main()
