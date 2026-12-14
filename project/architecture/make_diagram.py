#!/usr/bin/env python3
"""
SwarmSense – Edge-Fog-Cloud architecture diagram generator.
Outputs edge_fog_cloud_architecture.svg (no dependencies, Python 3 stdlib only).
Run:  python3 make_diagram.py
"""
import html

W, H = 1480, 980
COLS = [(30, 470, "#e8f1fb", "EDGE  ·  sensor node (ESP32 / Wokwi)", "#1f5fa8"),
        (510, 950, "#eaf6ec", "FOG  ·  local gateway (Docker)", "#2e7d32"),
        (990, 1450, "#f6eefb", "CLOUD  ·  central platform (VM / free tier)", "#6a1b9a")]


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


def arrow(x1, y1, x2, y2, color="#37474f", dashed=False, width=2.2, label=None,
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


parts = []
parts.append(f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" '
             f'viewBox="0 0 {W} {H}" font-family="Segoe UI, Helvetica, Arial, sans-serif">')
parts.append('''<defs>
<marker id="arr_37474f" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="#37474f"/></marker>
<marker id="arr_1f5fa8" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="#1f5fa8"/></marker>
<marker id="arr_2e7d32" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="#2e7d32"/></marker>
<marker id="arr_6a1b9a" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="#6a1b9a"/></marker>
<marker id="arr_d84315" markerWidth="9" markerHeight="9" refX="7.5" refY="3.2" orient="auto">
<path d="M0,0 L8,3.2 L0,6.4 z" fill="#d84315"/></marker>
</defs>''')
parts.append(f'<rect width="{W}" height="{H}" fill="#fafafa"/>')
parts.append(f'<text x="{W / 2}" y="38" font-size="22" font-weight="700" text-anchor="middle" fill="#12212e">'
             'SwarmSense – Edge–Fog–Cloud AIoT architecture</text>')
parts.append(f'<text x="{W / 2}" y="62" font-size="13" text-anchor="middle" fill="#607d8b">'
             'early swarm warning &amp; colony-state monitoring · data: Senger et al. (Zenodo 10407693) · simulated in Wokwi</text>')

# column panels
for x0, x1, fill, title, stroke in COLS:
    parts.append(f'<rect x="{x0}" y="80" width="{x1 - x0}" height="820" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    parts.append(f'<text x="{(x0 + x1) / 2}" y="112" font-size="16" font-weight="700" text-anchor="middle" fill="{stroke}">{esc(title)}</text>')

# ---------- EDGE ----------
parts.append(chip(60, 135, 410, 92, "", "#ffffff"))
parts.append('<text x="265" y="158" font-size="12.5" font-weight="700" text-anchor="middle" fill="#37474f">Sensors (real kit mirrored in Wokwi)</text>')
parts.append(chip(72, 168, 120, 46, "5× DS18B20\nt_i_1 … t_i_5", "#e3f2fd"))
parts.append(chip(202, 168, 120, 46, "BME280 / DHT22\nT · H · pressure", "#e3f2fd"))
parts.append(chip(332, 168, 126, 46, "HX711 load cell\nweight_kg", "#e3f2fd"))

parts.append(box(60, 245, 410, 205, "", fill="#ffffff"))
parts.append('<text x="265" y="270" font-size="12.5" font-weight="700" text-anchor="middle" fill="#37474f">Firmware · FreeRTOS (3 tasks + esp_timer)</text>')
parts.append(chip(75, 285, 175, 55, "taskAcq  prio 2  · 1 s\nDS18B20+BME280+HX711", "#fff3e0"))
parts.append(chip(280, 285, 175, 55, "taskInfer  prio 3\nwindow features + TinyML", "#fff3e0"))
parts.append(chip(75, 352, 175, 55, "taskCom  prio 1\nMQTT publish / subscribe", "#fff3e0"))
parts.append(chip(280, 352, 175, 55, "esp_timer ISR\nadaptive sampling tick", "#fff3e0"))
parts.append('<text x="265" y="432" font-size="10.5" text-anchor="middle" fill="#8d6e63">queue: sample→infer  ·  event queue: infer→com  ·  sem: Wi-Fi/mqtt ready</text>')

parts.append(box(60, 465, 410, 92, "", fill="#f3e5f5", stroke="#8e24aa"))
parts.append('<text x="265" y="490" font-size="12.5" font-weight="700" text-anchor="middle" fill="#6a1b9a">TinyML random forest (micromlgen → model.h, tree-vote confidence)</text>')
parts.append('<text x="265" y="512" font-size="11" text-anchor="middle" fill="#6a1b9a">clear case → local decision + explainable alert (retained MQTT)</text>')
parts.append('<text x="265" y="532" font-size="11" text-anchor="middle" fill="#6a1b9a">ambiguous window → escalate to Fog (cascaded inference)</text>')

parts.append(box(60, 572, 410, 74, "", fill="#eceff1", stroke="#78909c"))
parts.append('<text x="265" y="597" font-size="12" font-weight="700" text-anchor="middle" fill="#37474f">test_data.h replay harness (Senger windows)</text>')
parts.append('<text x="265" y="619" font-size="10.5" text-anchor="middle" fill="#546e7a">on-device accuracy [M], RAM / Flash [M], µs-level inference [I]</text>')

parts.append(box(60, 662, 410, 62, "", fill="#fff8e1", stroke="#f9a825"))
parts.append('<text x="265" y="686" font-size="12" font-weight="700" text-anchor="middle" fill="#f57f17">RAM buffer + store-and-forward on Wi-Fi outage</text>')
parts.append('<text x="265" y="706" font-size="10.5" text-anchor="middle" fill="#f57f17">retained alerts · periodic telemetry supersedes losses (QoS 0 shipped, see report)</text>')

# ---------- FOG ----------
parts.append(box(540, 135, 380, 92, "", fill="#ffffff", stroke="#43a047"))
parts.append('<text x="730" y="160" font-size="12.5" font-weight="700" text-anchor="middle" fill="#2e7d32">Mosquitto broker (Docker)</text>')
parts.append('<text x="730" y="182" font-size="10.5" text-anchor="middle" fill="#2e7d32">topics m2i2a/equipe25/edge|fog|cloud/#  ·  ACL + TLS</text>')
parts.append('<text x="730" y="202" font-size="10.5" text-anchor="middle" fill="#2e7d32">topic classes + retention (justified in report §3)</text>')

parts.append(box(540, 245, 380, 120, "", fill="#e8f5e9", stroke="#2e7d32"))
parts.append('<text x="730" y="272" font-size="12.5" font-weight="700" text-anchor="middle" fill="#1b5e20">Fog inference service (Python)</text>')
parts.append('<text x="730" y="295" font-size="10.8" text-anchor="middle" fill="#1b5e20">HistGradientBoosting · multi-hive fusion · peer-relative</text>')
parts.append('<text x="730" y="314" font-size="10.8" text-anchor="middle" fill="#1b5e20">anomaly score vs apiary neighbours (weather confounds cancel)</text>')
parts.append('<text x="730" y="337" font-size="10.8" text-anchor="middle" fill="#1b5e20">late warning horizon 2–5 days · buffers during broker outage</text>')

parts.append(box(540, 383, 380, 84, "", fill="#ffffff", stroke="#43a047"))
parts.append('<text x="730" y="408" font-size="12.5" font-weight="700" text-anchor="middle" fill="#2e7d32">Node-RED + SQLite</text>')
parts.append('<text x="730" y="430" font-size="10.8" text-anchor="middle" fill="#2e7d32">flows, local dashboard, raw minute data store,</text>')
parts.append('<text x="730" y="449" font-size="10.8" text-anchor="middle" fill="#2e7d32">nuisance masking (feeding · treatment · harvest)</text>')

parts.append(box(540, 485, 380, 84, "", fill="#fff8e1", stroke="#f9a825"))
parts.append('<text x="730" y="510" font-size="12.5" font-weight="700" text-anchor="middle" fill="#f57f17">Alert engine · explainable messages</text>')
parts.append('<text x="730" y="532" font-size="10.8" text-anchor="middle" fill="#f57f17">"−1.2 kg in 8 min at 12:40, centre temp fell"</text>')
parts.append('<text x="730" y="551" font-size="10.8" text-anchor="middle" fill="#f57f17">retained MQTT → alert message (dashboard/debug; Telegram unwired)</text>')

# ---------- CLOUD ----------
parts.append(box(1020, 135, 400, 100, "", fill="#f3e5f5", stroke="#8e24aa"))
parts.append('<text x="1220" y="160" font-size="12.5" font-weight="700" text-anchor="middle" fill="#6a1b9a">FastAPI REST + storage</text>')
parts.append('<text x="1220" y="182" font-size="10.8" text-anchor="middle" fill="#6a1b9a">POST /api/measurements · GET /api/model/latest</text>')
parts.append('<text x="1220" y="201" font-size="10.8" text-anchor="middle" fill="#6a1b9a">PostgreSQL · InfluxDB/Grafana · global dashboard</text>')

parts.append(box(1020, 253, 400, 100, "", fill="#ffffff", stroke="#8e24aa"))
parts.append('<text x="1220" y="278" font-size="12.5" font-weight="700" text-anchor="middle" fill="#6a1b9a">Training &amp; model registry</text>')
parts.append('<text x="1220" y="300" font-size="10.8" text-anchor="middle" fill="#6a1b9a">retraining (Colab / Python) · versioning,</text>')
parts.append('<text x="1220" y="319" font-size="10.8" text-anchor="middle" fill="#6a1b9a">quantization + pruning before Edge export</text>')

parts.append(box(1020, 371, 400, 100, "", fill="#ffffff", stroke="#8e24aa"))
parts.append('<text x="1220" y="396" font-size="12.5" font-weight="700" text-anchor="middle" fill="#6a1b9a">Drift detection &amp; monitoring</text>')
parts.append('<text x="1220" y="418" font-size="10.8" text-anchor="middle" fill="#6a1b9a">seasonal drift, load-cell drift (night-weight</text>')
parts.append('<text x="1220" y="437" font-size="10.8" text-anchor="middle" fill="#6a1b9a">recalibration) → retraining criterion (§4.3)</text>')

parts.append(box(1020, 489, 400, 80, "", fill="#ede7f6", stroke="#673ab7"))
parts.append('<text x="1220" y="514" font-size="12.5" font-weight="700" text-anchor="middle" fill="#4527a0">Seasonal / early-warning view (10+ days)</text>')
parts.append('<text x="1220" y="536" font-size="10.8" text-anchor="middle" fill="#4527a0">colony-state model: normal · honey flow · collapse risk</text>')

# ---------- arrows ----------
# Edge -> Fog (MQTT telemetry)
parts.append(arrow(470, 300, 540, 275, "#1f5fa8", label="MQTT (retained alerts)", label_dy=-12))
parts.append(arrow(470, 330, 540, 300, "#1f5fa8", label="escalate", label_dy=26, label_dx=-8))
parts.append(arrow(470, 500, 540, 520, "#d84315", label="alert (retained)", label_dy=24, label_dx=-24))
# Fog -> Cloud
parts.append(arrow(920, 300, 1020, 200, "#2e7d32", label="HTTPS REST", label_dy=-12, label_dx=12))
parts.append(arrow(920, 420, 1020, 420, "#2e7d32", label="aggregates", label_dy=20))
# Cloud -> Fog (model update)
parts.append(arrow(1020, 300, 920, 340, "#6a1b9a", dashed=True, label="model pull (REST)", label_dy=-12, label_dx=-28))
# Fog -> Edge (OTA-sim model params)
parts.append(arrow(540, 620, 470, 640, "#6a1b9a", dashed=True, label="OTA-sim params", label_dy=24, label_dx=30, label_anchor="end"))

# data flow summary strip
parts.append(box(60, 745, 860, 82, "", fill="#ffffff", stroke="#90a4ae"))
parts.append('<text x="490" y="772" font-size="12" font-weight="700" text-anchor="middle" fill="#37474f">Data path</text>')
parts.append('<text x="490" y="794" font-size="11" text-anchor="middle" fill="#455a64">sensors → 1 s sampling (adaptive) → 60-min window features → Edge forest → verdict / escalate</text>')
parts.append('<text x="490" y="813" font-size="11" text-anchor="middle" fill="#455a64">→ Fog fusion (per-hive + apiary) → Cloud storage, retraining, drift → model back down (dashed)</text>')

# legend
parts.append(box(990, 600, 430, 110, "", fill="#ffffff", stroke="#90a4ae"))
parts.append('<text x="1010" y="625" font-size="12" font-weight="700" fill="#37474f">Legend</text>')
parts.append('<path d="M 1010 645 L 1080 645" stroke="#37474f" stroke-width="2.2"/>')
parts.append('<text x="1090" y="649" font-size="10.5" fill="#455a64">data / telemetry flow</text>')
parts.append('<path d="M 1010 668 L 1080 668" stroke="#6a1b9a" stroke-width="2.2" stroke-dasharray="9 6"/>')
parts.append('<text x="1090" y="672" font-size="10.5" fill="#455a64">model update (fog pull / OTA-sim)</text>')
parts.append('<path d="M 1010 691 L 1080 691" stroke="#d84315" stroke-width="2.2"/>')
parts.append('<text x="1090" y="695" font-size="10.5" fill="#455a64">alert path (retained, explainable)</text>')

# placement justification summary
parts.append(box(990, 725, 430, 102, "", fill="#fff8e1", stroke="#f9a825"))
parts.append('<text x="1010" y="750" font-size="12" font-weight="700" fill="#f57f17">Why this placement</text>')
parts.append('<text x="1010" y="772" font-size="10.5" fill="#6d4c41">Edge: instant local decision, min bandwidth/energy (clear cases).</text>')
parts.append('<text x="1010" y="791" font-size="10.5" fill="#6d4c41">Fog: multi-hive context, works offline, 2–5 d warning horizon.</text>')
parts.append('<text x="1010" y="810" font-size="10.5" fill="#6d4c41">Cloud: heavy training, versioning, drift — not time-critical.</text>')

parts.append(f'<text x="{W / 2}" y="935" font-size="10.5" text-anchor="middle" fill="#90a4ae">'
             'SwarmSense · M2 I2A – Embedded Systems &amp; IoT · generated by make_diagram.py (do not edit the SVG by hand)</text>')
parts.append('</svg>')

open("edge_fog_cloud_architecture.svg", "w").write("\n".join(parts))
print("wrote edge_fog_cloud_architecture.svg")
