import csv
from io import BytesIO, StringIO
from xml.sax.saxutils import escape

from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from reportlab.graphics.shapes import Drawing, Rect, String
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def safe(value):
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + value
    return value


def plain(text):
    return str(text).replace("**", "")


def meta(report):
    s = report.snapshot
    return [
        report.title,
        report.created_at.isoformat(timespec="seconds"),
        s["source"],
        "Filters " + str(s.get("filters") or "All records"),
        "Coverage " + str(s.get("range") or "Selected source"),
        plain(s.get("summary", "")),
    ]


def csv_file(report):
    out = StringIO()
    writer = csv.writer(out)
    for i, b in enumerate(report.snapshot["blocks"]):
        if i:
            writer.writerow([])
        writer.writerow(list(map(safe, b["columns"])))
        writer.writerows([safe(v) for v in row] for row in b["rows"])
    return out.getvalue().encode("utf-8-sig")


def xlsx(report):
    book = Workbook()
    main = book.active
    main.title = "Executive summary"
    for line in meta(report):
        main.append([safe(line)])
    main.column_dimensions["A"].width = 120
    appendix = book.create_sheet("Query evidence")
    appendix.append(["Analysis", "SQL", "Parameters", "Method"])
    for i, b in enumerate(report.snapshot["blocks"], 1):
        main.append([safe(b["title"] + "  |  " + plain(b["summary"]))])
        main.append([safe(b["action"])])
        sheet = book.create_sheet(f"Result {i}")
        sheet.append([safe(c) for c in b["columns"]])
        for r in b["rows"]:
            sheet.append([safe(v) for v in r])
        sheet.auto_filter.ref = sheet.dimensions
        sheet.freeze_panes = "A2"
        if len(b["columns"]) > 1 and len(b["rows"]) > 1:
            chart = BarChart()
            chart.title = b["title"]
            chart.type = "bar"
            end = min(sheet.max_row, 16)
            chart.add_data(Reference(sheet, min_col=2, min_row=1, max_row=end), titles_from_data=True)
            chart.set_categories(Reference(sheet, min_col=1, min_row=2, max_row=end))
            sheet.add_chart(chart, get_column_letter(sheet.max_column + 2) + "2")
        appendix.append(
            [
                safe(b["title"]),
                safe(b["query"]["sql"]),
                safe(str(b["query"]["params"])),
                safe(b["method"]),
            ]
        )
    for sheet in book:
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF", size=12)
            cell.fill = PatternFill("solid", fgColor="4F46E5")
            if sheet != main:
                sheet.column_dimensions[cell.column_letter].width = 36
        sheet.row_dimensions[1].height = 24
    out = BytesIO()
    book.save(out)
    return out.getvalue()


def bars(rows):
    data = [(str(r[0])[:30], r[1]) for r in rows[:8] if len(r) > 1 and isinstance(r[1], (int, float))]
    if not data:
        return Spacer(1, 4)
    d = Drawing(690, len(data) * 19 + 10)
    scale = 310 / (max(abs(v) for _, v in data) or 1)
    for i, (key, value) in enumerate(reversed(data)):
        d.add(String(0, i * 19 + 4, key, fontSize=9))
        d.add(
            Rect(
                210,
                i * 19 + 2,
                abs(value) * scale,
                11,
                fillColor=colors.HexColor("#4F46E5" if value >= 0 else "#EF4444"),
                strokeColor=None,
            )
        )
        d.add(String(535, i * 19 + 4, f"{value:,.2f}", fontSize=9))
    return d


def pdf(report):
    buf = BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        title=report.title,
        leftMargin=38,
        rightMargin=38,
        topMargin=42,
        bottomMargin=42,
    )
    styles = getSampleStyleSheet()
    styles["Heading2"].textColor = colors.HexColor("#4F46E5")

    def p(v, style="BodyText"):
        return Paragraph(escape(plain(v)), styles[style])

    def footer(canvas, doc):
        canvas.setFillColor(colors.HexColor("#4F46E5"))
        canvas.drawString(38, 19, "InsightAI    /    Business intelligence")
        canvas.drawRightString(790, 19, str(doc.page))

    story = [p("InsightAI   /   Analysis report", "Heading2"), p(report.title, "Title")]
    story.extend(p(line) for line in meta(report)[1:] if line)
    story.append(p("Executive summary", "Heading2"))
    blocks = report.snapshot["blocks"]
    for b in blocks:
        story.append(p(b["title"] + "   |   " + b["summary"]))
    for b in blocks:
        story.extend(
            [
                Spacer(1, 12),
                p(b["title"], "Heading2"),
                p(b["summary"]),
                p(b["method"]),
                bars(b["rows"]),
                p("Recommended action · " + b["action"]),
                p(b["limitation"]),
                Spacer(1, 8),
            ]
        )
        for offset in range(0, len(b["columns"]), 7):
            cells = [
                [p(str(v)[:100], "Normal") for v in r[offset : offset + 7]]
                for r in [b["columns"]] + b["rows"][:16]
            ]
            t = Table(cells, colWidths=[742 / len(cells[0])] * len(cells[0]), repeatRows=1)
            t.setStyle(
                TableStyle(
                    [
                        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#dedcff")),
                        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#f6f7fb")]),
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                    ]
                )
            )
            story.append(t)
        if len(b["rows"]) > 16:
            story.append(p("First 16 result rows shown. Use Excel for the full result."))
    story.extend([PageBreak(), p("Appendix   /   Query evidence", "Heading1")])
    for b in blocks:
        story.extend(
            [
                p(b["title"], "Heading2"),
                p(b["query"]["sql"], "Code"),
                p("Parameters " + str(b["query"]["params"])),
            ]
        )
    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()


FORMATS = {
    "pdf": (pdf, "application/pdf"),
    "xlsx": (xlsx, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    "csv": (csv_file, "text/csv"),
}
