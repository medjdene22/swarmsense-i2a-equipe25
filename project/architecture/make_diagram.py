#!/usr/bin/env python3
"""
SwarmSense – Edge-Fog-Cloud architecture diagram generator.
Outputs edge_fog_cloud_architecture.svg next to this script (no dependencies,
Python 3 stdlib only).

It shows the system as implemented (2026-12-18): one Docker Compose stack
(project/docker-compose.yml) for the Fog and the Cloud, an ESP32 node
simulated in Wokwi, MQTT over TLS between them. Every box and arrow below was
read from the code; when the code changes, change this file and regenerate.

Run:  python3 make_diagram.py            (from any directory)
"""
import html
import os

W, H = 1480, 980
COLS = [(30, 470, "#e8f1fb", "EDGE  ·  sensor node (ESP32 / Wokwi)", "#1f5fa8"),
        (510, 950, "#eaf6ec", "FOG  ·  broker, inference service, dashboards (Docker)", "#2e7d32"),
        (990, 1450, "#f6eefb", "CLOUD  ·  FastAPI + PostgreSQL (Docker)", "#6a1b9a")]

DARK, BLUE, GREEN, PURPLE, ORANGE = "#37474f", "#1f5fa8", "#2e7d32", "#6a1b9a", "#d84315"
INK, MUTED = "#212121", "#546e7a"


def esc(s):
    return html.escape(s, quote=True)


def box(x, y, w, h, label, sub=None, fill="#ffffff", stroke="#455a64", rx=8,
        fs=14, bold=True, sub_fs=11):
    s = f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{rx}" fill="{fill}" stroke="{stroke}" stroke-width="1.6"/>'
    if sub:
        s += (f'<text x="{x + w / 2}" y="{y + h / 2 - 6}" font-size="{fs}" font-weight="{"700" if bold else "400"}" '
              f'text-anchor="middle" fill="#212121">{esc(label)}</text>')
        s += (f'<text x="{x + w / 2}" y="{y + h / 2 + 14}" font-size="{sub_fs}" text-anchor="middle" '
              f'fill="#546e7a">{esc(sub)}</text>')
    else:
        s += (f'<text x="{x + w / 2}" y="{y + h / 2 + 5}" font-size="{fs}" font-weight="{"700" if bold else "400"}" '
              f'text-anchor="middle" fill="#212121">{esc(label)}</text>')
    return s


def arrow(x1, y1, x2, y2, color=DARK, dashed=False, width=2.2, label=None,
          label_dx=0, label_dy=-8, curve=None, label_anchor="middle"):
    dash = ' stroke-dasharray="9 6"' if dashed else ""
    path = f'M {x1} {y1} L {x2} {y2}' if not curve else f'M {x1} {y1} Q {curve[0]} {curve[1]} {x2} {y2}'
    s = (f'<path d="{path}" stroke="{color}" stroke-width="{width}" fill="none"{dash} '
         f'marker-end="url(#arr_{color.strip("#")})"/>')
    if label:
        mx, my = (x1 + x2) / 2 + label_dx, (y1 + y2) / 2 + label_dy
        s += (f'<text x="{mx}" y="{my}" font-size="11.5" text-anchor="{label_anchor}" fill="{color}" '
              f'stroke="#ffffff" stroke-width="3.5" paint-order="stroke" font-weight="600">{esc(label)}</text>')
    return s


def chip(x, y, w, h, label, fill):
    s = (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="5" fill="{fill}" stroke="#90a4ae" stroke-width="1.4"/>')
    lines = label.split("\n") if label else []
    n = len(lines)
    for i, ln in enumerate(lines):
        cy = y + h / 2 + 4.5 + (i - (n - 1) / 2) * 15
        s += (f'<text x="{x + w / 2}" y="{cy}" font-size="11.5" text-anchor="middle" fill="#37474f">{esc(ln)}</text>')
    return s


def text(x, y, s, size=10.8, fill=INK, anchor="middle", weight="400"):
    """One line of text inside a box (box titles: weight="700", size 12.5)."""
    return (f'<text x="{x}" y="{y}" font-size="{size}" text-anchor="{anchor}" fill="{fill}" '
            f'font-weight="{weight}">{esc(s)}</text>')


parts = []
parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
             f'viewBox="0 0 {W} {H}" font-family="Segoe UI, Helvetica, Arial, sans-serif">')
parts.append(f'''<defs>
<marker id="arr_{DARK[1:]}" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="{DARK}"/></marker>
<marker id="arr_{BLUE[1:]}" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="{BLUE}"/></marker>
<marker id="arr_{GREEN[1:]}" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="{GREEN}"/></marker>
<marker id="arr_{PURPLE[1:]}" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="{PURPLE}"/></marker>
<marker id="arr_{ORANGE[1:]}" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="{ORANGE}"/></marker>
</defs>''')
parts.append(f'<rect width="{W}" height="{H}" fill="#fafafa"/>')
parts.append(text(W / 2, 38, "SwarmSense – Edge–Fog–Cloud AIoT architecture", 22, "#12212e", weight="700"))
parts.append(text(W / 2, 62, "swarm warning in beehives  ·  node simulated in Wokwi (ESP32)  ·  "
                             "Fog and Cloud in one Docker Compose stack  ·  data: Senger et al. (Zenodo 10407693)",
                  13, "#607d8b"))

# column panels
for x0, x1, fill, title, stroke in COLS:
    parts.append(f'<rect x="{x0}" y="80" width="{x1 - x0}" height="575" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    parts.append(text((x0 + x1) / 2, 112, title, 16, stroke, weight="700"))

# ---------- EDGE (content x 60..470, centre 265) ----------
parts.append(box(60, 130, 410, 86, "", fill="#ffffff"))
parts.append(text(265, 150, "Sensors (Wokwi parts of diagram.json)", 12.5, weight="700"))
parts.append(chip(62, 160, 97, 46, "5× DS18B20\n(brood nest)", "#e3f2fd"))
parts.append(chip(165, 160, 97, 46, "1× DS18B20\n(outside)", "#e3f2fd"))
parts.append(chip(268, 160, 97, 46, "DHT22\nhumidity", "#e3f2fd"))
parts.append(chip(371, 160, 97, 46, "HX711\nweight (kg)", "#e3f2fd"))

parts.append(box(60, 228, 410, 196, "", fill="#ffffff"))
parts.append(text(265, 249, "Firmware · FreeRTOS: 3 tasks + adaptive sampling timer", 12.5, weight="700"))
parts.append(chip(75, 262, 180, 56, "taskAcq  prio 2\nreads the sensors every\nsample_ms", "#fff3e0"))
parts.append(chip(275, 262, 180, 56, "taskInfer  prio 3\n60 samples → 8 features\n→ forest (model.h)", "#fff3e0"))
parts.append(chip(75, 328, 180, 56, "taskCom  prio 1\nMQTT publish / subscribe\nreconnect, offline queue", "#fff3e0"))
parts.append(chip(275, 328, 180, 56, "esp_timer, every 5 s\nsampling period: 1 s calm,\n100 ms while alerted", "#fff3e0"))
parts.append(text(265, 408, "modes: replay (test_data.h → on-device accuracy [M])  ·  live (Wi-Fi + MQTT)", 10.5, "#8d6e63"))

parts.append(box(60, 436, 410, 112, "", fill="#f3e5f5", stroke="#8e24aa"))
parts.append(text(265, 458, "Edge forest · RandomForest 8 × depth 6 (model.h)", 12.5, PURPLE, weight="700"))
parts.append(text(265, 479, "abnormal = number of trees that did not vote “normal”", 11, PURPLE))
parts.append(text(265, 498, "alert ≥ 8 of 8  → edge/alerts (retained)", 11, PURPLE))
parts.append(text(265, 517, "escalate ≥ 4 of 8: window marked for the Fog model", 11, PURPLE))
parts.append(text(265, 536, "verdict {ts, key, cls, abnormal, n_trees, escalate, f[8]}", 11, PURPLE))

parts.append(box(60, 560, 410, 74, "", fill="#fff8e1", stroke="#f9a825"))
parts.append(text(265, 582, "Bounded offline queue", 12, "#f57f17", weight="700"))
parts.append(text(265, 602, "up to 8 verdicts / alerts while the broker is away; more are dropped", 10.5, "#f57f17"))
parts.append(text(265, 618, "replayed on reconnect  ·  the heartbeat is never queued", 10.5, "#f57f17"))

# ---------- FOG (content x 540..920, centre 730) ----------
parts.append(box(540, 130, 380, 170, "", fill="#e8f5e9", stroke="#2e7d32"))
parts.append(text(730, 152, "Fog inference service (fog/fog/service.py)", 12.5, "#1b5e20", weight="700"))
parts.append(text(730, 174, "HistGradientBoosting on the 8 Edge features as sent", 10.8, "#1b5e20"))
parts.append(text(730, 192, "+ 3 deviations from the other hives (last 30 min)", 10.8, "#1b5e20"))
parts.append(text(730, 216, "alert when P(swarm window) ≥ 0.8263", 10.8, "#1b5e20"))
parts.append(text(730, 240, "SQLite spool (bounded): kept until the Cloud accepts", 10.8, "#1b5e20"))
parts.append(text(730, 264, "pulls the newest model from the Cloud registry", 10.8, "#1b5e20"))
parts.append(text(730, 286, "publishes fog/verdict  ·  fog/status (retained)", 10.8, "#1b5e20"))

parts.append(box(540, 312, 380, 70, "", fill="#ffffff", stroke="#43a047"))
parts.append(text(730, 334, "Node-RED dashboard (/ui)", 12.5, GREEN, weight="700"))
parts.append(text(730, 355, "subscribes edge/# and fog/status", 10.8, GREEN))
parts.append(text(730, 373, "weight  ·  brood-nest temperature  ·  events  ·  Fog status", 10.8, GREEN))

parts.append(box(540, 394, 380, 70, "", fill="#ffffff", stroke="#43a047"))
parts.append(text(730, 416, "InfluxDB + Grafana", 12.5, GREEN, weight="700"))
parts.append(text(730, 437, "time series from the Fog: measurements, features,", 10.8, GREEN))
parts.append(text(730, 455, "verdicts, alerts  ·  dashboard provisioned, view-only", 10.8, GREEN))

parts.append(box(540, 476, 380, 104, "", fill="#ffffff", stroke="#43a047"))
parts.append(text(730, 498, "Mosquitto broker", 12.5, GREEN, weight="700"))
parts.append(text(730, 519, "accounts edge25 · fog25 · nodered25  ·  topic ACL", 10.8, GREEN))
parts.append(text(730, 538, "TLS listener 8883 in container (public 9521 on the server, private CA)  ·  plain local only", 10.8, GREEN))
parts.append(text(730, 557, "topics m2i2a/equipe25/edge/# and fog/#", 10.8, GREEN))

# ---------- CLOUD (content x 1020..1420, centre 1220) ----------
parts.append(box(1020, 130, 400, 106, "", fill="#f3e5f5", stroke="#8e24aa"))
parts.append(text(1220, 150, "FastAPI Cloud (cloud/app.py)", 12.5, PURPLE, weight="700"))
parts.append(text(1220, 169, "ingest needs X-API-Key when CLOUD_API_TOKEN is set", 10.8, PURPLE))
parts.append(text(1220, 187, "POST /api/measurements  ·  POST /api/fog/status", 10.8, PURPLE))
parts.append(text(1220, 205, "public reads: overview · hives · series · alerts · drift", 10.8, PURPLE))
parts.append(text(1220, 223, "plain HTTP on the private Compose network", 10.8, PURPLE))

parts.append(box(1020, 246, 400, 80, "", fill="#ffffff", stroke="#8e24aa"))
parts.append(text(1220, 266, "PostgreSQL + web dashboard", 12.5, PURPLE, weight="700"))
parts.append(text(1220, 286, "apiaries · hives · measurements · alert_logs", 10.8, PURPLE))
parts.append(text(1220, 303, "telegram_links · model_versions", 10.8, PURPLE))
parts.append(text(1220, 320, "dashboard at / and /ui (static/index.html, no build)", 10.8, PURPLE))

parts.append(box(1020, 336, 400, 76, "", fill="#ffffff", stroke="#8e24aa"))
parts.append(text(1220, 356, "Model registry (MODEL_DIR)", 12.5, PURPLE, weight="700"))
parts.append(text(1220, 375, "POST /api/model: multipart file, version, metrics", 10.8, PURPLE))
parts.append(text(1220, 391, "bundled model published as v1 at first start", 10.8, PURPLE))
parts.append(text(1220, 406, "newest version served by GET /api/model/latest", 10.8, PURPLE))

parts.append(box(1020, 422, 400, 68, "", fill="#ffffff", stroke="#8e24aa"))
parts.append(text(1220, 442, "Drift monitor (cloud/drift.py)", 12.5, PURPLE, weight="700"))
parts.append(text(1220, 462, "window features vs the training reference:", 10.8, PURPLE))
parts.append(text(1220, 479, "flagged hive = retraining criterion  ·  GET /api/drift", 10.8, PURPLE))

parts.append(box(1020, 500, 400, 68, "", fill="#ffffff", stroke="#8e24aa"))
parts.append(text(1220, 520, "Telegram bot (cloud/telegram_bot.py)", 12.5, PURPLE, weight="700"))
parts.append(text(1220, 540, "/link <CODE>  ·  /status  ·  /unlink", 10.8, PURPLE))
parts.append(text(1220, 557, "alerts to the chats linked to the hive's apiary", 10.8, PURPLE))

parts.append(box(1020, 606, 400, 40, "Beekeeper  ·  Telegram chat", fill="#fff8e1", stroke="#f9a825", fs=12.5))

# ---------- arrows ----------
# Edge -> Fog: MQTT over TLS, one edge/verdict per window (broker box 476..580, Edge forest box 436..548)
parts.append(arrow(470, 452, 540, 496, BLUE, label="edge/verdict", label_dy=-6))
parts.append(arrow(470, 492, 540, 528, BLUE, label="edge/sensors", label_dy=-6))
parts.append(arrow(470, 532, 540, 560, ORANGE, label="edge/alerts", label_dy=-6))
# Fog -> Edge: retained parameters
parts.append(arrow(540, 572, 470, 597, PURPLE, dashed=True, label="edge/commande/model", label_dy=14))
# Fog -> Cloud: HTTP REST
parts.append(arrow(920, 176, 1020, 168, GREEN, label="POST /api/measurements", label_dy=-8))
parts.append(arrow(920, 222, 1020, 208, GREEN, label="POST /api/fog/status", label_dy=-8))
# Cloud -> Fog: model pull
parts.append(arrow(1020, 380, 920, 264, PURPLE, dashed=True, label="GET /api/model/latest", label_dy=-72))
# Cloud -> beekeeper
parts.append(arrow(1220, 568, 1220, 606, ORANGE, label="≤ 1 alert per hive per 120 s", label_dx=12, label_dy=5,
                   label_anchor="start"))

# ---------- data path ----------
parts.append(box(60, 672, 860, 118, "", fill="#ffffff", stroke="#90a4ae"))
parts.append(text(490, 694, "Data path", 12, weight="700"))
parts.append(text(490, 716, "sensors → sample every 1 s (100 ms while the Edge is alerted) → 60-sample window → 8 features → Edge forest", 11, "#455a64"))
parts.append(text(490, 736, "→ edge/verdict on every window (+ edge/alerts, retained, when all 8 trees vote abnormal) → Mosquitto (TLS)", 11, "#455a64"))
parts.append(text(490, 756, "→ Fog model on the same 8 features + peer deviations → fog/verdict; alert when P(swarm window) ≥ 0.8263", 11, "#455a64"))
parts.append(text(490, 776, "→ REST → Cloud: PostgreSQL, dashboard, drift monitor, Telegram alerts  ·  new models travel back (dashed)", 11, "#455a64"))

# ---------- MQTT topics ----------
parts.append(box(60, 802, 860, 78, "", fill="#ffffff", stroke="#90a4ae"))
parts.append(text(490, 824, "MQTT topics (prefix m2i2a/equipe25)", 12, weight="700"))
parts.append(text(490, 846, "Edge → Fog: edge/sensors (heartbeat)  ·  edge/verdict (8 features + Edge decision)  ·  edge/alerts (retained)", 11, "#455a64"))
parts.append(text(490, 866, "Fog → Edge: edge/commande/model (retained parameters)   ·   Fog → dashboards: fog/verdict  ·  fog/status (retained)", 11, "#455a64"))

# ---------- legend ----------
parts.append(box(990, 672, 430, 104, "", fill="#ffffff", stroke="#90a4ae"))
parts.append(text(1010, 694, "Legend", 12, anchor="start", weight="700"))
parts.append(f'<path d="M 1010 712 L 1080 712" stroke="{BLUE}" stroke-width="2.2"/>')
parts.append(text(1090, 716, "Edge → Fog: MQTT messages (TLS 8883)", 10.5, "#455a64", anchor="start"))
parts.append(f'<path d="M 1010 732 L 1080 732" stroke="{GREEN}" stroke-width="2.2"/>')
parts.append(text(1090, 736, "Fog → Cloud: HTTP REST", 10.5, "#455a64", anchor="start"))
parts.append(f'<path d="M 1010 752 L 1080 752" stroke="{ORANGE}" stroke-width="2.2"/>')
parts.append(text(1090, 756, "alerts (retained edge/alerts · Telegram)", 10.5, "#455a64", anchor="start"))
parts.append(f'<path d="M 1010 768 L 1080 768" stroke="{PURPLE}" stroke-width="2.2" stroke-dasharray="9 6"/>')
parts.append(text(1090, 772, "model pull (Cloud → Fog) · retained parameters (Fog → Edge)", 10.5, "#455a64", anchor="start"))

# ---------- placement ----------
parts.append(box(990, 788, 430, 92, "", fill="#fff8e1", stroke="#f9a825"))
parts.append(text(1010, 810, "Why this placement", 12, "#f57f17", anchor="start", weight="700"))
parts.append(text(1010, 831, "Edge: features + forest on the node; decides alone at 8 of 8 votes.", 10.5, "#6d4c41", anchor="start"))
parts.append(text(1010, 851, "Fog: peer context, spool while the Cloud is away, dashboards.", 10.5, "#6d4c41", anchor="start"))
parts.append(text(1010, 871, "Cloud: storage, dashboard, model registry, drift, Telegram alerts.", 10.5, "#6d4c41", anchor="start"))

parts.append(text(W / 2, 935, "SwarmSense · M2 I2A – Embedded Systems & IoT · Equipe 25 · "
                             "generated by make_diagram.py (do not edit the SVG by hand)", 10.5, "#90a4ae"))
parts.append('</svg>')

out = os.path.join(os.path.dirname(os.path.abspath(__file__)), "edge_fog_cloud_architecture.svg")
with open(out, "w", encoding="utf-8") as f:
    f.write("\n".join(parts))
print(f"wrote {out}")
