"""CSV and PDF export for scheduling simulations (PDF needs the 'reportlab' package)."""
from __future__ import annotations

import csv
from datetime import datetime
from typing import Iterable, List

from algorithms.scheduling_common import ScheduleResult

PALETTE = ["#4F8EF7", "#22B8CF", "#7C6FF0", "#38B27F", "#E8A33D", "#E5617A", "#8B9BB4", "#B76FD6"]


def color_for(index: int) -> str:
    return PALETTE[index % len(PALETTE)]


def export_metrics_csv(result: ScheduleResult, path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["Process", "Name", "Arrival", "Burst", "First Start", "Completion",
                    "Turnaround", "Waiting", "Response", "Abs Deadline", "Missed"])
        for m in result.metrics:
            w.writerow([m.pid, m.name, m.arrival, m.burst, m.first_start, m.completion,
                        m.turnaround, m.waiting, m.response, m.deadline if m.deadline is not None else "",
                        "yes" if m.missed else "no"])
        w.writerow([])
        w.writerow(["Algorithm", result.label])
        for k, v in result.summary.items():
            w.writerow([k, round(v, 4) if isinstance(v, float) else v])


def export_rows_csv(headers: List[str], rows: Iterable[Iterable], path: str) -> None:
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(headers)
        w.writerows(rows)


def export_pdf(result: ScheduleResult, path: str, title: str = "ProcessX Simulation Report") -> None:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.graphics.shapes import Drawing, Rect, String, Line
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=18 * mm, rightMargin=18 * mm,
                            topMargin=16 * mm, bottomMargin=16 * mm, title=title)
    story = [Paragraph(title, styles["Title"]),
             Paragraph(f"Generated {datetime.now():%Y-%m-%d %H:%M} - educational simulation data, "
                       "not real operating-system measurements.", styles["Italic"]),
             Spacer(1, 6 * mm), Paragraph("Configuration", styles["Heading2"])]
    cfg = [["Algorithm", result.label]]
    if result.quantum:
        cfg.append(["Time quantum", str(result.quantum)])
    cfg.append(["Jobs", str(result.summary["jobs"])])
    story += [_table(cfg, colors, [40 * mm, 60 * mm], header=False), Spacer(1, 5 * mm),
              Paragraph("Input Data", styles["Heading2"])]
    inp = [["Process", "Arrival", "Burst"] + (["Abs deadline"] if any(m.deadline is not None for m in result.metrics) else [])]
    has_dl = len(inp[0]) == 4
    for m in result.metrics:
        inp.append([m.pid, m.arrival, m.burst] + ([m.deadline] if has_dl else []))
    story += [_table(inp, colors), Spacer(1, 5 * mm), Paragraph("Gantt Chart", styles["Heading2"])]

    width, height = 170 * mm, 34 * mm
    end = max(result.summary["total_time"], 1)
    d = Drawing(width, height)
    groups = []
    for s in result.segments:
        key = s.group or s.pid
        if key and key not in groups:
            groups.append(key)
    scale = (width - 6) / end
    for s in result.segments:
        x, w = 3 + s.start * scale, s.duration * scale
        if s.is_idle:
            fill, label = colors.HexColor("#D5DAE3"), ""
        else:
            fill, label = colors.HexColor(color_for(groups.index(s.group or s.pid))), s.pid
        d.add(Rect(x, 12, w, 18, fillColor=fill, strokeColor=colors.white, strokeWidth=0.6))
        if label and w > 9 * len(label) * 0.5:
            d.add(String(x + w / 2, 18, label, fontSize=7, textAnchor="middle", fillColor=colors.white))
        d.add(String(x, 3, str(s.start), fontSize=6, textAnchor="middle"))
    d.add(String(3 + end * scale, 3, str(end), fontSize=6, textAnchor="middle"))
    story += [d, Spacer(1, 4 * mm), Paragraph("Per-Process Results", styles["Heading2"])]
    res = [["Process", "Completion", "Turnaround", "Waiting", "Response"] + (["Missed"] if has_dl else [])]
    for m in result.metrics:
        res.append([m.pid, m.completion, m.turnaround, m.waiting, m.response] + (["YES" if m.missed else "no"] if has_dl else []))
    story += [_table(res, colors), Spacer(1, 5 * mm), Paragraph("Performance Metrics", styles["Heading2"])]
    s = result.summary
    perf = [["Average waiting time", f"{s['avg_waiting']:.2f}"], ["Average turnaround time", f"{s['avg_turnaround']:.2f}"],
            ["Average response time", f"{s['avg_response']:.2f}"], ["CPU utilization", f"{s['cpu_utilization']:.1f}%"],
            ["Throughput (jobs/unit)", f"{s['throughput']:.3f}"], ["Context switches", str(s["context_switches"])],
            ["Deadline misses", str(s["deadline_misses"])], ["Total time", str(s["total_time"])]]
    story.append(_table(perf, colors, [60 * mm, 40 * mm], header=False))
    doc.build(story)


def _table(rows, colors, col_widths=None, header=True):
    from reportlab.platypus import Table, TableStyle
    t = Table([[str(c) for c in r] for r in rows], colWidths=col_widths, hAlign="LEFT")
    style = [("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#C5CCD8")), ("FONTSIZE", (0, 0), (-1, -1), 9),
             ("TOPPADDING", (0, 0), (-1, -1), 3), ("BOTTOMPADDING", (0, 0), (-1, -1), 3)]
    if header:
        style += [("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1B2438")),
                  ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    else:
        style += [("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF1F6"))]
    t.setStyle(TableStyle(style))
    return t
