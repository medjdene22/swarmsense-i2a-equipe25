#!/usr/bin/env python3
"""
SwarmSense – Gantt chart generator (05_Planification).
Reads gantt.mmd (Mermaid source) for the authoritative task list and renders
the same plan as an SVG + PDF (no external dependencies; python3 + cairosvg
for the PDF step).

Run:  python3 make_gantt.py            # writes gantt_initial.svg + .pdf
"""
import html
import re
import subprocess
import sys
from datetime import date, datetime

W, H = 1500, 860
D0, D1 = date(2026, 11, 1), date(2027, 1, 14)
MILESTONES = {
    "M0": ("2026-11-01", "registration"),
    "M1": ("2026-11-15", "project sheet"),
    "M2": ("2026-12-06", "arch. + prototype"),
    "M3": ("2026-12-20", "AI + MQTT"),
    "M4": ("2027-01-03", "final ZIP"),
    "M5": ("2027-01-14", "demo"),
}

TASKS = [
    # (section, label, start, end, critical)
    ("WP1 Scoping", "Problem statement & use cases", "2026-11-01", "2026-11-08", False),
    ("WP1 Scoping", "State of the art (10+ refs)", "2026-11-08", "2026-11-15", False),
    ("WP2 Architecture", "Edge/Fog/Cloud design & diagrams", "2026-11-15", "2026-11-27", True),
    ("WP2 Architecture", "Topic/QoS/security design", "2026-11-27", "2026-12-02", False),
    ("WP3 Firmware", "Wokwi project + wiring", "2026-11-16", "2026-11-26", True),
    ("WP3 Firmware", "FreeRTOS tasks + queues + timer", "2026-11-26", "2026-12-04", True),
    ("WP3 Firmware", "Sensor preprocessing + JSON", "2026-11-26", "2026-12-04", False),
    ("WP4 Communication", "Mosquitto + ACL/TLS setup", "2026-11-29", "2026-12-09", False),
    ("WP4 Communication", "Fog service + REST to cloud", "2026-12-09", "2026-12-17", True),
    ("WP4 Communication", "Outage & robustness tests", "2026-12-17", "2026-12-21", False),
    ("WP5 Storage", "SQLite/Influx + Node-RED/Grafana", "2026-11-29", "2026-12-13", False),
    ("WP6 AI", "Dataset download & preparation", "2026-11-22", "2026-12-02", True),
    ("WP6 AI", "Edge tree training + export", "2026-12-02", "2026-12-09", True),
    ("WP6 AI", "Fog model + peer-relative score", "2026-12-09", "2026-12-17", True),
    ("WP6 AI", "Compression study", "2026-12-17", "2026-12-22", False),
    ("WP7 Experiments", "S1/S2/S3 + cascade comparison", "2026-12-13", "2026-12-25", True),
    ("WP7 Experiments", "Latency/energy/cost measurements", "2026-12-25", "2026-12-30", False),
    ("WP8 Report", "Report writing", "2026-12-13", "2026-12-31", True),
    ("WP8 Report", "Video + README + repo cleanup", "2026-12-22", "2027-01-01", False),
    ("WP10 Demo", "Demonstration preparation", "2026-12-27", "2027-01-08", False),
]

PALETTE = ["#90caf9", "#a5d6a7", "#ffcc80", "#ef9a9a", "#ce93d8", "#80cbc4", "#fff59d"]
SOLID, DASHED = "#37474f", "#b0bec5"


def x_of(d: date) -> float:
    return 320 + (d - D0).days / (D1 - D0).days * (W - 360)


def main():
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
             f'font-family="Segoe UI, Helvetica, Arial, sans-serif">',
             f'<rect width="{W}" height="{H}" fill="#fafafa"/>',
             f'<text x="{W / 2}" y="34" font-size="20" font-weight="700" text-anchor="middle" '
             f'fill="#12212e">SwarmSense – project Gantt (1 Nov 2026 – 14 Jan 2027)</text>',
             f'<text x="{W / 2}" y="56" font-size="12" text-anchor="middle" fill="#607d8b">'
             f'initial plan (Milestone 1) · red = critical path · diamonds = milestones</text>']

    # weekly grid + month labels
    y0, row_h = 110, 32
    d = D0
    while d <= D1:
        x = x_of(d)
        parts.append(f'<line x1="{x}" y1="{y0 - 18}" x2="{x}" y2="{y0 + len(TASKS) * row_h + 40}" '
                     f'stroke="#eeeeee" stroke-width="1"/>')
        if d.day <= 7:
            parts.append(f'<line x1="{x}" y1="{y0 - 18}" x2="{x}" y2="{y0 + len(TASKS) * row_h + 40}" '
                         f'stroke="#e0e0e0" stroke-width="1"/>')
            parts.append(f'<text x="{x + 4}" y="{y0 - 22}" font-size="11" fill="#78909c">'
                         f'{d.strftime("%b %Y")}</text>')
        d = date.fromordinal(d.toordinal() + 7)

    y = y0
    section = None
    for sec, label, s, e, crit in TASKS:
        if sec != section:
            section = sec
            parts.append(f'<text x="12" y="{y + 20}" font-size="12" font-weight="700" fill="#455a64">{html.escape(sec)}</text>')
        xs, xe = x_of(datetime.strptime(s, "%Y-%m-%d").date()), x_of(datetime.strptime(e, "%Y-%m-%d").date())
        color = "#e53935" if crit else PALETTE[[t[0] for t in TASKS].index(sec) % len(PALETTE)]
        parts.append(f'<text x="150" y="{y + 20}" font-size="11" fill="#37474f">{html.escape(label)}</text>')
        parts.append(f'<rect x="{xs}" y="{y + 6}" width="{max(xe - xs, 4)}" height="18" rx="4" '
                     f'fill="{color}" fill-opacity="0.85" stroke="#546e7a" stroke-width="0.8"/>')
        parts.append(f'<text x="{xs + 4}" y="{y + 19}" font-size="9.5" fill="#ffffff">{s[5:]} → {e[5:]}</text>')
        y += row_h

    # milestones
    ym = y0 + len(TASKS) * row_h + 24
    for name, (dstr, desc) in MILESTONES.items():
        x = x_of(datetime.strptime(dstr, "%Y-%m-%d").date())
        parts.append(f'<line x1="{x}" y1="{y0 - 18}" x2="{x}" y2="{ym}" stroke="#d84315" '
                     f'stroke-width="1.4" stroke-dasharray="5 4"/>')
        parts.append(f'<rect x="{x - 7}" y="{ym - 7}" width="14" height="14" fill="#d84315" '
                     f'transform="rotate(45 {x} {ym})"/>')
        parts.append(f'<text x="{x}" y="{ym + 28}" font-size="11" font-weight="700" text-anchor="middle" '
                     f'fill="#d84315">{name}</text>')
        parts.append(f'<text x="{x}" y="{ym + 42}" font-size="9" text-anchor="middle" fill="#8d6e63">{html.escape(desc)}</text>')

    parts.append(f'<text x="{W / 2}" y="{H - 12}" font-size="10" text-anchor="middle" fill="#90a4ae">'
                 f'generated by make_gantt.py · source of truth: gantt.mmd</text></svg>')

    open("gantt_initial.svg", "w").write("\n".join(parts))
    print("wrote gantt_initial.svg")
    try:
        import cairosvg
        cairosvg.svg2pdf(url="gantt_initial.svg", write_to="gantt_initial.pdf")
        print("wrote gantt_initial.pdf")
    except Exception as e:                        # noqa: BLE001
        print(f"PDF step skipped: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
