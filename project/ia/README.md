# ia/ – data & AI pipeline

Prepares the BeeObserver windows, trains and exports the Edge forest, trains
the Fog model, sets the alert thresholds and measures what the deployed
rules achieve. Dependencies are pinned in `requirements.txt` (pandas 3.1.2,
scikit-learn 1.10.0): joblib pickles are **not** portable across
scikit-learn versions, so regenerate the artifacts after any deliberate
upgrade and re-run `check_f6_consistency.py`.

## Run order

From `ia/`:

| Step | Command | Writes |
|---|---|---|
| 1 | `python3 prep_dataset.py --zip <archive> --include <event subsets> --out ../04_Donnees/prepared_real` (or `--data <dir>`) | `windows.csv`, `splits.json`, `prep_stats.json` |
| 2 | `python3 verify_splits.py --prep ../04_Donnees/prepared_real` | PASS/FAIL table, exit code |
| 3 | `python3 make_edge_artifacts.py --prep ../04_Donnees/prepared_real --edge ../edge/wokwi` | `edge/wokwi/model.h`, `edge/wokwi/test_data.h`, `04_Donnees/ia/edge_model.joblib`, `metrics_edge.json` |
| 4 | `python3 train_fog_model.py --prep ../04_Donnees/prepared_real --out ../fog/fog` | `fog/fog/model_fog.joblib` (copied to `cloud/models/`), `cloud/models/reference_stats.json`, `04_Donnees/ia/metrics_fog.json`, `fog_model_selection.json` |
| 5 | `python3 alert_budget.py --prep ../04_Donnees/prepared_real` | `04_Donnees/ia/alert_budget.json` |
| 6 | `python3 check_f6_consistency.py --prep ../04_Donnees/prepared_real --edge ../edge/wokwi --log ../03_Simulation/logs/wokwi_replay_<date>.log` | `04_Donnees/ia/f6_consistency.json` |
| 7 | `python3 benchmark_scenarios.py --prep ../04_Donnees/prepared_real [--skip-network]` | `04_Donnees/ia/metrics_scenarios.json` |

Steps 5–7 read the artifacts of steps 3 and 4. `--skip-network` leaves out
the live MQTT round trip and REST latency of step 7 (they need a running
stack). `prepared_real/windows.csv` is not in git: step 1 is needed on a
fresh clone (`splits.json` and `prep_stats.json` are committed).

Synthetic fallback, for a smoke test of the pipeline only and always
declared as synthetic: `python3 synth_data.py --out ../04_Donnees/synthetic
--hives 14 --days 30`, then step 1 with `--data ../04_Donnees/synthetic`.

## Scripts

| Script | Role |
|---|---|
| `prep_dataset.py` | Streams the hive CSVs file by file, from a directory (`--data`) or a ZIP (`--zip`, optional `--include` substrings); accepts the real and the synthetic schema. Cuts the windows, computes the 8 features, the labels and the nuisance flag, and makes hive-disjoint splits plus leave-one-hive-out folds. |
| `synth_data.py` | Generates a same-schema synthetic dataset with injected swarm, feeding, harvest and treatment events (fallback, smoke test). |
| `verify_splits.py` | **Leakage verification** of a prepared directory: train / val / test hive sets pairwise disjoint, every window in exactly one split and consistent with `splits.json`, counts equal to `prep_stats.json`, folds disjoint and complete. Exit code 0 only if all PASS. |
| `alert_policy.py` | **The alert policy, in one place**: the false-alarm budget, the choice of the calibration hives, and the two "budget → threshold" functions. Imported by training, export and the benchmark, so the deployed rule and the reported study always agree. |
| `edge_rule.py` | The Edge vote rule shared by every script and the firmware: reads `EDGE_ALERT_VOTES` / `EDGE_ESCALATE_VOTES` from `model.h`, per-tree votes, the rule itself, threshold rounding to a 1/256 lattice. |
| `metrics_events.py` | **Episode-level metrics**: detection within 7 days before to 24 h after a swarm, lead time, false alarms per hive-month, and the share of episodes that random alerts at the measured rate would also "detect". |
| `make_edge_artifacts.py` | Trains the baseline decision tree and the Edge forest on the usable train windows, rounds the split thresholds (loss measured), calibrates the vote rule out of fold, evaluates on the test hives, exports `model.h` (micromlgen + vote thresholds), `test_data.h` (300 class-balanced replay windows of the test split), `edge_model.joblib`, `metrics_edge.json`. |
| `train_fog_model.py` | Adds the peer features, selects the Fog configuration by leave-one-hive-out over the non-test hives that carry swarm windows (`--skip-selection` reuses the recorded one), calibrates the threshold out of fold, trains the final model on the train hives, evaluates it against a logistic-regression baseline, writes the bundle (model, feature order, imputer, threshold) and the drift reference. |
| `alert_budget.py` | Table budget → threshold for the Fog and budget → vote count for the Edge, each derived out of fold on the calibration hives and then measured on the test hives. Budgets tried: 3, 7, 15, 30, 60, 90, 180 per hive-month. |
| `benchmark_scenarios.py` | S1 all-Cloud / S2 Fog / S3 Edge alone / S4 cascade on the test hives, each with the rule it deploys; plus uplink bytes per minute from the real message sizes [M], live MQTT round trip and REST latency [M] (unless `--skip-network`), PC and device inference time (device: newest Wokwi replay log) [I], energy per day and hardware cost [E]. |
| `check_f6_consistency.py` | **Annex F.6**: (1) every row of `test_data.h` comes from the real test split; (2) the PC forest under the export rule and the exported C model (compiled with g++) agree on the same 300 inputs, PASS at ≥ 99 %; (3) with `--log`, the on-device accuracy is within 0.01 of the C result. |
| `compress_model.py` | Compression study on the test hives: decision trees, smaller and bigger forests, and the deployed forest with 1/256 thresholds — accuracy, macro-F1, exported C size [M], PC inference time [I]. |
| `loho_eval.py` | Validation-protocol study with the Edge forest recipe: random row split vs leave-one-hive-out vs leave-one-group-out. The public windows carry no apiary metadata, so a group is 3 consecutive hive keys: a proxy, reported as such. |
| `edge_model_search.py` | Eight random-forest recipes trained on the train hives and scored on the validation and test hives, with the exported size; no candidate beat the shipped configuration on validation macro-F1 beyond noise (`04_Donnees/ia/edge_model_search.json`). |
| `export_demo_windows.py` | Exports the demo apiary replayed by the emulator: a test hive around one of its swarm events and the hives that share the most hours with it, one slot per wall-clock hour, features and label only. → `04_Donnees/ia/demo_apiary.json`. |
| `emu_apiary.py` | Multi-hive MQTT emulator (option E): each node replays a real window, applies the forest and the vote rule exactly like the firmware and publishes `edge/verdict`, `edge/alerts`, `edge/sensors`; it listens to `fog/verdict` and counts the Fog's alerts against the true labels; it reconnects by itself and counts every refused publish. Used by `03_Simulation/e2e_test.py` and `robustness_test.sh`. |

## Windows, features, labels

A window is 60 minutes of minute samples, moved by 30 minutes. The node
computes the same 8 features as `prep_dataset.py` and sends them, in this
order, as `f` in `edge/verdict` (a missing value is `null`); the Fog uses
them as received.

```
w_step_kg, w_slope_kgh, grad_cm_mean, grad_cm_var,
t_center_mean, t_out_mean, h_mean, hour_frac
```

| Feature | Definition over the window |
|---|---|
| `w_step_kg` | max(weight) − min(weight) |
| `w_slope_kgh` | least-squares slope of the weight, kg per hour (0 if a weight is missing) |
| `grad_cm_mean`, `grad_cm_var` | mean and variance of the centre-margin gradient t3 − 0.5·(t1 + t5) |
| `t_center_mean` | mean of the brood-nest centre temperature t3 (valid readings) |
| `t_out_mean` | mean of the outside temperature |
| `h_mean` | mean of the humidity |
| `hour_frac` | hour of the window centre / 24 |

Labels: `0 normal · 1 pre-swarm (24 h–7 d before swarm) · 2 imminent (<24h) ·
3 post-swarm (<24h after)`. On the real data 0.8 % of the windows are swarm
windows.

The Fog model takes the same 8 features plus three peer deviations
(`peer_dev_w`, `peer_dev_grad`, `peer_dev_slope`): own value minus the
median of the other hives — in training, the other windows of the same
wall-clock hour; at serving time, the other hives seen in the last 30
minutes (`fog/fog/model.py`).

## Models and decision rules

* **Edge**: RandomForest, 8 trees × depth 6, exported by micromlgen to
  `edge/wokwi/model.h` (about 70.7 KB). `abnormal` = number of trees that
  did not vote "normal". Local alert when all 8 vote abnormal
  (`EDGE_ALERT_VOTES` 8); `escalate` true from 4 (`EDGE_ESCALATE_VOTES` 4),
  the largest escalation set that stays within 15 % of the windows.
* **Fog**: HistGradientBoosting (max_depth 3, 8 leaves, 300 iterations),
  selected by leave-one-hive-out over a 12-configuration grid. Alert when
  P(swarm window) = 1 − P(normal) ≥ 0.8263, the threshold stored in the
  model file.
* The system alerts when either does (S4 cascade).

## Alert policy

An alarm trades detections against false alarms, so the trade-off is set by
one number, `FALSE_ALARMS_PER_HIVE_MONTH = 30` in `alert_policy.py`:
about one false alert per hive per day. False alarms are counted per
calendar month of observation, outside the 8 days around each swarm
(`metrics_events.py`).

* **Calibration hives**: 20 non-test hives — every hive with a swarm event
  plus the hives without swarm windows that have the most windows. Test
  hives are never used.
* **Fog threshold**: the smallest P(swarm) that leaves at most
  budget × observed hive-months normal windows at or above it, on
  out-of-fold predictions of the calibration hives.
* **Edge votes**: the smallest abnormal-vote count that respects the same
  budget on out-of-fold votes. When no count does, the strictest rule
  (8 of 8) is kept — which is the case on this data
  (`alert_votes_meet_budget: false` in `metrics_edge.json`).
* **Why 30**: on the held-out hives the alert precision stays near 5 % at
  every budget, so a higher budget buys more messages, not better alerts
  (the table is `04_Donnees/ia/alert_budget.json`).

## Leakage rules (spec §4.3)

* Splits are by **hive key**, never by row: train / val / test = 33 / 11 /
  11 hives, 315,307 / 70,112 / 120,277 windows (505,696 windows, 55 hives).
* Nuisance windows (feeding / honey harvest / treatment within ±2 h) are
  flagged and excluded from training, but kept in evaluation, where their
  alerts count as false alarms.
* A missing Edge feature becomes 0 on the PC, exactly as the firmware does.
* Thresholds and the Fog configuration are chosen out of fold on non-test
  hives only; the test hives serve to confirm.
* Peer deviations are computed leave-one-out: a window is compared with the
  other windows of its hour, never with itself.
* `verify_splits.py` re-checks the split files; run it after every new
  preparation.

## What the models achieve (2026-12-18)

On the 11 held-out test hives (120,277 windows, 4 swarm episodes) the
deployed rules detect little. Edge alone (alert when all 8 trees vote
abnormal): window recall 0.205, precision 0.054, 30.2 false alarms per
hive-month. Fog (P(swarm window) ≥ 0.8263): window recall 0.127, precision
0.063, 16.1 false alarms per hive-month; its argmax accuracy of 0.956
mostly reflects that 0.8 % of the windows are swarm windows (macro-F1
0.275). Each rule flags 3 of the 4 episodes, 2 of them before the swarm, and
the cascade (Edge alert OR Fog alert) flags 4 of 4 at 37.1 false alarms per
hive-month. Alert precision is ~5–6 % everywhere while 0.8 % of windows are
swarm windows, and alerts placed at random at the same rate would also
"detect" almost every episode, so the episode counts are not evidence of
skill by themselves. On the class-balanced replay set (300 windows,
75 per class) the simulated device answers 0.323 [M], identical to the PC
forest and to the exported C code; that figure is not comparable with an
accuracy on the full test split, where almost every window is normal.

Sources: `04_Donnees/ia/metrics_scenarios.json` (S1–S4),
`03_Simulation/logs/f6_consistency_2026-12-18.log`.
