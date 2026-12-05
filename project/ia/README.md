# ia/ – data & AI pipeline

| Script | Role |
|---|---|
| `synth_data.py` | generates a same-schema synthetic BeeObserver dataset (fallback + smoke test) |
| `prep_dataset.py` | windows (60 min, hop 30) + 8 edge features + 4-class labels + nuisance mask + **hive-independent** splits (train/val/test + LOHO folds) |
| `make_edge_artifacts.py` | trains baseline DT + edge RF, evaluates on held-out hives, exports `edge/wokwi/model.h` (micromlgen) and `test_data.h` (F.6 replay set) |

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

Run order: `synth_data.py` (or real data) → `prep_dataset.py` →
`make_edge_artifacts.py`. Fog/Cloud models (LSTM/GBM, drift) land here in
Milestone 3.
