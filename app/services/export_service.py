"""Excel (.xlsx) and PDF (.pdf) timetable export generators."""

from html import escape
from io import BytesIO
from typing import Any

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def build_timetable_grid(
    *,
    entries: list[dict[str, Any]],
    working_days: list[str],
    periods: list[dict[str, Any]],
    subjects_by_id: dict[str, str],
    teachers_by_id: dict[str, str],
    rooms_by_id: dict[str, str],
    classes_by_id: dict[str, str],
    filter_class_id: str | None = None,
    filter_teacher_id: str | None = None,
) -> tuple[list[str], list[list[str]]]:
    """Build a 2D table (header + rows) of Day x Period timetable cells."""
    filtered = [
        e
        for e in entries
        if (not filter_class_id or e["class_id"] == filter_class_id)
        and (not filter_teacher_id or e["teacher_id"] == filter_teacher_id)
    ]
    slot_map: dict[tuple[str, int], list[str]] = {}
    for e in filtered:
        subj = subjects_by_id.get(e["subject_id"], e["subject_id"])
        teach = teachers_by_id.get(e["teacher_id"], e["teacher_id"])
        room = rooms_by_id.get(e["classroom_id"], e["classroom_id"])
        cls = classes_by_id.get(e["class_id"], e["class_id"])
        label = f"{subj}\n{teach} | {room}"
        if not filter_class_id:
            label = f"[{cls}] {label}"
        slot_map.setdefault((e["day_of_week"], e["period_number"]), []).append(label)

    headers = ["Period / Time"] + list(working_days)
    rows: list[list[str]] = []
    for p in sorted(periods, key=lambda x: x["period_number"]):
        p_num = p["period_number"]
        p_label = f"{p['label']}\n({p['start_time']} - {p['end_time']})"
        row = [p_label]
        for d in working_days:
            if p.get("is_break"):
                row.append(f"BREAK ({p.get('break_type') or 'Break'})")
            else:
                items = slot_map.get((d, p_num), [])
                row.append("\n---\n".join(items) if items else "-")
        rows.append(row)
    return headers, rows


def export_timetable_excel(title: str, headers: list[str], rows: list[list[str]]) -> bytes:
    """Export a timetable grid to an .xlsx byte buffer."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Timetable"

    ws.append([title])
    ws["A1"].font = Font(size=14, bold=True)
    ws.append([])
    ws.append(headers)

    header_fill = PatternFill(start_color="1E3A8A", end_color="1E3A8A", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=3, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for r_idx, row in enumerate(rows, start=4):
        ws.append(row)
        for c_idx in range(1, len(row) + 1):
            cell = ws.cell(row=r_idx, column=c_idx)
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

    for col in ws.columns:
        col_letter = col[0].column_letter
        ws.column_dimensions[col_letter].width = 24

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def export_timetable_pdf(title: str, headers: list[str], rows: list[list[str]]) -> bytes:
    """Export a timetable grid to a landscape A4 PDF byte buffer."""
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=landscape(A4), leftMargin=20, rightMargin=20, topMargin=20, bottomMargin=20)
    styles = getSampleStyleSheet()
    elements = [
        Paragraph(escape(title), styles["Title"]),
        Spacer(1, 10),
    ]

    table_data = [headers] + rows
    table = Table(table_data, repeatRows=1)
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, -1), 8),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buf.getvalue()
