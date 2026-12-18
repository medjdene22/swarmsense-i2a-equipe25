# Project sheet — SwarmSense (Milestone 1 content, kept current)

## Identity

| Field | Value |
|---|---|
| Team | **Equipe 25** (5 members, see `00_Equipe/`) |
| Project manager | Medjdene Imad Eddine — imadmedjdene@gmail.com |
| Members | Abdellaoui Mohammed · AitAmeur Mohamed Ilyas · Gaceb Hicham · Medjdene Imad Eddine · Abada Mohamed Abderrahmane |
| Title | **SwarmSense** — an Edge–Fog–Cloud AIoT system for early swarm warning and colony-state monitoring |
| Domain | Precision agriculture (apiculture) |
| Track | Research (optional startup file) |
| Hardware | Simulation only (Wokwi), real hardware optional |

## Problem

Beekeepers report unprecedented colony losses. Two failure modes dominate:

1. **Swarming** — a new queen hatches and up to a third of the colony leaves.
   Inspections are weekly at best, so queen cells are found too late and swarm
   events are missed or imprecisely dated.
2. **Slow collapse** — disease, queen loss, forage dearth: visible only when it
   is already advanced.

Target users: hobbyist and professional beekeepers (Germany: ~100k+ colonies in
citizen-science projects alone), bee-health advisors, researchers.

## Idea

A low-cost hive kit (5 internal DS18B20 probes, outside climate, HX711 scale —
mirroring the real BeeObserver kit) plus a three-layer AI chain that turns raw
signals into warnings with different horizons:

- **Edge** (ESP32): TinyML random forest (8×depth6) on 60-min window features →
  instant local decision + explainable alert (weight range + gradient in the
  window), adaptive sampling to save energy.
- **Fog** (Docker gateway): multi-hive fusion, **peer-relative anomaly
  detection** (a hive deviating from its apiary neighbours under the same
  weather is suspicious — confounders cancel), 2–5 day warnings, offline buffer.
- **Cloud** (FastAPI + PostgreSQL): apiary dashboard, Telegram alerts, model
  registry (the Fog pulls new models), drift monitor on the input features.

Innovation points: hive-independent validation (leave-one-hive-out — a gap
flagged in the literature), brood-nest thermal profile (5 probes: centre-margin
gradient and its variance), weight decomposition (beekeeper jumps vs forager
flux vs trend), cascaded inference (clear cases stay on the Edge).

## Data

Senger et al. (2023), *Data in Brief* 52:110015 — 78 colonies, Germany,
2019–2022, minute/hourly/daily + raw 5–10 s, merged inspection events
(queen cell, swarm, feeding, harvest, treatment, death). Zenodo 10407693
(blocked our egress, HTTP 403 — acquired via the Kaggle mirror, see
`docs/05_data_acquisition.md`). Prepared from the streamed event subsets:
505 696 windows over the **55 hive keys present in those subsets** (hive-disjoint
train/val/test 33/11/11; the remaining source colonies have no files in the
extracted subsets). Plus a synthetic fallback generator with the same schema
for pipeline testing (always declared as synthetic).

## Preliminary state of the art (to complete to ≥10 references in the report)

- **Dataset & citizen science:** Senger, Gruber, Kluss, Johannsen (2023),
  *Weight, temperature and humidity sensor data of honey bee colonies in
  Germany, 2019–2022*, Data in Brief 52:110015. DOI 10.1016/j.dib.2023.110015
- **Precision apiculture / hive monitoring:** Zacepins et al. (University of
  Latvia) — remote hive monitoring and temperature-based colony state
  *(verify exact references on Google Scholar before citing)*
- **Swarm detection from hive weight/scale data:** literature on daily weight
  curves and step-drop signatures *(team to pin exact citations — the M2
  report will carry the final list of 10+)*
- **TinyML on microcontrollers:** TensorFlow Lite Micro / emlearn / micromlgen
  / Edge Impulse (tool docs, cited as software references)
- **Edge–Fog–Cloud AIoT architectures:** survey literature on inference
  placement and dynamic offloading *(team selection)*

> Rule: every citation must be real and verifiable — placeholders above must be
> replaced before submission (academic integrity, spec §9).

## Requirements embedded in the design

E1 problem/constraints · E2 FreeRTOS 3 tasks · E3 3 sensors + JSON ·
E4 Edge–Fog–Cloud diagram · E5 MQTT+REST+security · E6 storage+dashboard ·
E7 AI per layer + S1/S2/S3 comparison · E8 reproducible simulation.

## Risks

| Risk | Mitigation |
|---|---|
| Swarm events rare (class imbalance) | balanced replay set, macro-F1 reported, pre/imminent windows from event subsets |
| Simulation timing unreliable | label [I] in report, method stated (Annex F.7) |
| Public broker flaky | own Mosquitto deployed on the project server (accounts, ACL, TLS) + ACL/TLS evidence |
| Zenodo download blocked | retry loop; schema-ready pipeline; synthetic fallback declared |
