# ia/ – data & AI pipeline

| Script | Role |
|---|---|
| `synth_data.py` | generates a same-schema synthetic BeeObserver dataset (fallback + smoke test) |
| `prep_dataset.py` | windows (60 min, hop 30) + 8 edge features + 4-class labels + nuisance mask + **hive-independent** splits (train/val/test + LOHO folds) |
| `verify_splits.py` | **leakage verification**: asserts the prepared data really splits BY HIVE (pairwise-disjoint hive keys, counts vs `prep_stats.json`, LOHO folds disjoint) — PASS/FAIL table, exit code |
| `make_edge_artifacts.py` | trains baseline DT + edge RF, evaluates on held-out hives, exports `edge/wokwi/model.h` (micromlgen) and `test_data.h` (F.6 replay set) |
| `check_f6_consistency.py` | **Annex F.6**: replay-set provenance vs `prepared_real`, PC-vs-C agreement on the same inputs (compiles `model.h` with g++), device-printout cross-check |
| `benchmark_scenarios.py` | S1 all-Cloud / S2 Fog / S3 Edge / S4 cascade comparison on the held-out test hives (quality [M], bytes/min [M], energy [E], cost [E], latency [M]) |
| `train_fog_model.py` | fog HGB (edge + peer-relative features) → `fog/fog/model_fog.joblib` |
| `loho_eval.py`, `compress_model.py` | validation-protocol study (row split vs LOHO vs LOAO) and model-compression study |
| `emu_apiary.py` | multi-hive MQTT emulator (option E load/outage tests, verdict monitor) |
| `edge_model_search.py` | Edge model search over 8 RF recipes (val + test held-out hives, micromlgen size); shipped config was not beaten — see `04_Donnees/ia/edge_model_search.json` |

Dependencies are pinned in `requirements.txt` (pandas 3.1.2 / sklearn 1.10.0):
joblib pickles are **not** portable across sklearn versions, so regenerate
`edge_model.joblib` / `model_fog.joblib` after any deliberate upgrade and
re-run `check_f6_consistency.py`. Canonical scenario metrics live in
`04_Donnees/ia/metrics_scenarios.json` (the old synthetic-era copy that used
to sit in this folder was removed 2026-12-10).

Feature vector (order matters — must match the C code):

```
w_step_kg, w_slope_kgh, grad_cm_mean, grad_cm_var,
t_center_mean, t_out_mean, h_mean, hour_frac
```

Labels: `0 normal · 1 pre-swarm (24h–7d before swarm) · 2 imminent (<24h) ·
3 post-swarm (<24h after)`.

Leakage rules (spec §4.3): splits are by **hive key**, never by row; nuisance
windows (feeding / harvest / treatment within ±2 h) are excluded from training
but kept in evaluation to count false alarms.

Run order: `prep_dataset.py` (real ZIP or `--data`) → `verify_splits.py` →
`make_edge_artifacts.py` + `train_fog_model.py` → `check_f6_consistency.py`,
`benchmark_scenarios.py`, `compress_model.py`, `loho_eval.py`,
`edge_model_search.py`. Fog model = HistGradientBoosting with peer-relative
features (served by `fog/fog/service.py`, imputer applied at runtime);
Cloud drift endpoint registers model versions (training itself is this
pipeline, run by an operator/scheduler).
