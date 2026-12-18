"""Excel (.xlsx) and PDF (.pdf) report generation services."""

from io import BytesIO
from datetime import datetime
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def generate_excel_report(title: str, headers: list[str], rows: list[list[Any]]) -> BytesIO:
    """Create a formatted Excel workbook in memory and return its BytesIO stream."""
    wb = Workbook()
    ws = wb.active
    ws.title = "LibraSpace Report"

    ws.append([f"LibraSpace — {title}"])
    ws.append([f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')}"])
    ws.append([])
    ws.append(headers)

    header_fill = PatternFill(start_color="1D2238", end_color="1D2238", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=4, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font

    for row in rows:
        ws.append([str(v) if v is not None else "" for v in row])

    for col in ws.columns:
        max_len = max(len(str(c.value or "")) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 42)

    stream = BytesIO()
    wb.save(stream)
    stream.seek(0)
    return stream


def generate_pdf_report(title: str, headers: list[str], rows: list[list[Any]]) -> BytesIO:
    """Create a styled landscape PDF report in memory using ReportLab."""
    stream = BytesIO()
    doc = SimpleDocTemplate(stream, pagesize=landscape(A4), topMargin=28, bottomMargin=28)
    styles = getSampleStyleSheet()

    elements = [
        Paragraph(f"LibraSpace — {title}", styles["Title"]),
        Paragraph(f"Generated on {datetime.now().strftime('%Y-%m-%d %H:%M')}", styles["Normal"]),
        Spacer(1, 14),
    ]

    table_data = [headers] + [[str(v) if v is not None else "" for v in row] for row in rows]
    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1D2238")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("PADDING", (0, 0), (-1, -1), 6),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    stream.seek(0)
    return stream
