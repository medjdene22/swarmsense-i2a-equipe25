# Milestone 3 (J3) submission checklist — due Sunday 20 December 2026

J3 = WP4 (communication/broker/security) + WP5 (storage/dashboard) + WP6 (AI pipeline).
Content is complete and verified 2026-12-14; this file is the send-off checklist.
(Confirm the preferred format/subject with the instructor if unsure, as for M2.)

## What to send

| Item | File | Status |
|---|---|---|
| M3 PDF (project sheet + architecture + M3 progress + cloud/telegram/funnel + diagram) | `docs/milestone3_submission.pdf` | ✅ generated 2026-12-14 |
| Architecture diagram (standalone) | `architecture/edge_fog_cloud_architecture.svg` | ✅ current (PostgreSQL Cloud) |
| Public code repository | https://github.com/medjdene22/swarmsense-i2a-equipe25 | ✅ pushed through `main` |
| Wokwi public project (re-upload current sources first) | https://wokwi.com/projects/482526531106418689 | ⚠️ re-upload `03_Simulation/wokwi_upload/` (NTP-wait firmware) |

Suggested subject: `[M3-I2A][SEI][PROJET]-Equipe 25` — instructor in To, all members in Cc.

## J3 evidence (all [M], 2026-12-14 unless noted)

- **WP4** broker/topics/security: own Mosquitto auth+ACL (entrypoint passwords),
  TLS via EMQX Cloud **and** Tailscale Funnel :443 to own Fog (Wokwi connected,
  CA-pinned, after firmware NTP-wait fix); `docker stop` recovery 75/75+75/75
  (`logs/wp4_own_broker_2026-12-14.log`); QoS final policy declared in
  `docs/01_...md` §2 (publisher QoS 0 + retained + Fog spool).
- **WP5** storage/dashboard: Cloud on **PostgreSQL** (compose stack smoke OK),
  Fog SQLite spool/flush (E2E B3: 61 measurements recovered), Node-RED dashboard
  + SQLite rows live, Grafana + InfluxDB provisioned with data.
- **WP6** AI: real Senger data 505,696 windows, hive-disjoint splits (19/19 PASS),
  Edge RF + Fog HGB (+peer features), compression study, LOHO −3.4 pts leakage gap,
  S1/S2/S3/S4 benchmark (`04_Donnees/ia/metrics_scenarios.json`), Annex F.6 PASS
  (PC=C=0.320), Edge model search (shipped RF not beaten), **Fog model-pull loop
  wired & proven** (cloud registry → fog hot-reload, log `model reloaded from cloud`).
- **Test suites:** `03_Simulation/e2e_test.py` **16/16 PASS** and
  `telegram_e2e_test.py` **9/9 PASS** — logs `logs/e2e_2026-12-14.log`,
  `logs/telegram_e2e_2026-12-14.log`, `logs/verify_splits_2026-12-14.log`,
  `logs/f6_consistency_2026-12-14.log`.

## Team actions before sending

1. Re-upload `03_Simulation/wokwi_upload/` to the public Wokwi project and
   confirm replay still prints `Accuracy on the Edge: 0.320`.
2. Skim the PDF for stale M2-era numbers (regenerated 2026-12-14 numbers are in
   `docs/03_...md` §3/§12).
3. Send with the subject above; keep this checklist + logs in the repo as evidence.
