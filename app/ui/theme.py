"""SaaS UI theme (Light/Dark), custom school branding, and responsive timetable grid."""

from html import escape
from typing import Any
import streamlit as st


def apply_saas_theme(dark_mode: bool, primary_color: str = "#1E3A8A", accent_color: str = "#3B82F6") -> None:
    bg = "#0F172A" if dark_mode else "#F8FAFC"
    card_bg = "#1E293B" if dark_mode else "#FFFFFF"
    text = "#F1F5F9" if dark_mode else "#0F172A"
    muted = "#94A3B8" if dark_mode else "#64748B"
    border = "#334155" if dark_mode else "#E2E8F0"

    st.markdown(
        f"""
        <style>
        .stApp {{
            background-color: {bg};
            color: {text};
        }}
        .brand-banner {{
            background: linear-gradient(135deg, {primary_color}, {accent_color});
            padding: 1.1rem 1.5rem;
            border-radius: 14px;
            color: #FFFFFF;
            margin-bottom: 1.25rem;
            box-shadow: 0 4px 14px rgba(0, 0, 0, 0.12);
        }}
        .brand-banner h2 {{
            margin: 0;
            font-size: 1.45rem;
            font-weight: 700;
            color: #FFFFFF;
        }}
        .brand-banner p {{
            margin: 0.25rem 0 0 0;
            opacity: 0.92;
            font-size: 0.9rem;
        }}
        .kpi-card {{
            background: {card_bg};
            border: 1px solid {border};
            border-radius: 12px;
            padding: 1rem 1.1rem;
            margin-bottom: 0.75rem;
        }}
        .kpi-label {{
            font-size: 0.78rem;
            color: {muted};
            text-transform: uppercase;
            letter-spacing: 0.04em;
        }}
        .kpi-value {{
            font-size: 1.6rem;
            font-weight: 700;
            color: {text};
            margin-top: 0.2rem;
        }}
        .tt-scroll {{
            overflow-x: auto;
            border-radius: 12px;
            border: 1px solid {border};
            background: {card_bg};
        }}
        .tt-table {{
            width: 100%;
            border-collapse: collapse;
            font-size: 0.85rem;
        }}
        .tt-table th {{
            background: {primary_color};
            color: #FFFFFF;
            padding: 10px 8px;
            text-align: center;
            font-weight: 600;
        }}
        .tt-table td {{
            border: 1px solid {border};
            padding: 8px;
            vertical-align: top;
            text-align: center;
            color: {text};
            min-width: 120px;
        }}
        .tt-break {{
            background: rgba(245, 158, 11, 0.14);
            font-weight: 600;
        }}
        .tt-pill {{
            display: inline-block;
            padding: 4px 8px;
            border-radius: 8px;
            background: rgba(59, 130, 246, 0.14);
            border-left: 3px solid {accent_color};
            margin: 2px 0;
            text-align: left;
            width: 100%;
        }}
        @media (max-width: 768px) {{
            .brand-banner h2 {{ font-size: 1.15rem; }}
            .kpi-value {{ font-size: 1.25rem; }}
        }}
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_brand_banner(school_name: str, tagline: str | None, branch_name: str | None = None, role: str | None = None) -> None:
    subtitle_parts = [tagline or "Smart Academic Scheduling"]
    if branch_name:
        subtitle_parts.append(f"Branch: {branch_name}")
    if role:
        subtitle_parts.append(f"Role: {role.replace('_', ' ').title()}")
    st.markdown(
        f"""
        <div class="brand-banner">
            <h2>{escape(school_name or "School Timetable System")}</h2>
            <p>{escape("  |  ".join(subtitle_parts))}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_row(items: list[tuple[str, str | int]]) -> None:
    cols = st.columns(len(items))
    for col, (label, val) in zip(cols, items):
        col.markdown(
            f"""
            <div class="kpi-card">
                <div class="kpi-label">{escape(str(label))}</div>
                <div class="kpi-value">{escape(str(val))}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )


def render_html_timetable(headers: list[str], rows: list[list[str]]) -> None:
    th_html = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body_rows: list[str] = []
    for row in rows:
        tds: list[str] = []
        for idx, cell in enumerate(row):
            if idx == 0:
                tds.append(f"<td><strong>{escape(cell).replace(chr(10), '<br>')}</strong></td>")
            elif cell.startswith("BREAK"):
                tds.append(f"<td class='tt-break'>{escape(cell)}</td>")
            elif cell == "-":
                tds.append("<td>-</td>")
            else:
                blocks = cell.split("\n---\n")
                pills = "".join(
                    f"<div class='tt-pill'>{escape(b).replace(chr(10), '<br>')}</div>"
                    for b in blocks
                )
                tds.append(f"<td>{pills}</td>")
        body_rows.append(f"<tr>{''.join(tds)}</tr>")

    st.markdown(
        f"<div class='tt-scroll'><table class='tt-table'><thead><tr>{th_html}</tr></thead><tbody>{''.join(body_rows)}</tbody></table></div>",
        unsafe_allow_html=True,
    )
