# Replaying original instrument code

These checks exercise the restored originals. The new library has its own tests. Use the project root as working directory and keep one Bash session for all sections. The first four sections run entirely from the supplied project. The last check also reads the original input archive.

## Executed results

All five original command-line programs completed. The observer checks called the archived functions directly. Verification of all 680 restored files passed before and after execution. These runs cover selected instruments and the listed inputs.

| Original | Result |
|---|---|
| Regime observer | 485 snapshots and 29,177 input flags. All eight recorded transition directions agreed with the observed input flag. Of 29,176 nonzero rotations, 155 tied or exceeded that score. The identity-corrected fraction is 156/29,177. |
| Hub recurrence | 17 recurrences with Jaccard similarity at least 0.6, separated by more than 50 snapshot positions. The largest separation was 6,480 ticks. |
| Criticality probe | All six original unit tests passed. The first 1,024 historical ticks contained 21 runs above the 75th percentile of firing variance. The longest lasted 66 ticks. The threshold of 50 tail observations was unmet. |
| IAAFT ensemble | The median over 19 matched surrogates was 15 runs. The exploratory two-sided fraction was 0.10. This small ensemble checks execution and gives coarse probability resolution. |
| Clock verifier | 1,023 adjacent intervals, 204 detected peak spacings and 15 rolling windows from the same segment. The split points below divide this test segment for inspecting output. They carry no phase interpretation. |
| Core ingester and H derivation | Two synthetic rows gave the expected H, topology adjustment, free-energy proxy, dissipative fraction and reward. Across the historical 29,177-row table, 28,993 H and F values matched the direct formulas to six decimal places. The original skipped 184 rows without suitable measurements. |

## 1. Isolate the run

The recorded environment was Python 3.12.16, NumPy 2.3.5, SciPy 1.17.0, pandas 2.2.3 and scikit-learn 1.8.0. The original observer imports scikit-learn. These checks use the archived transition labels directly without fitting clusters or training a runtime. Use a private working volume with at least 100 MB free. Temporary outputs stay in the displayed directory.

```bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 PYTHONDONTWRITEBYTECODE=1
export WORK
WORK="$(mktemp -d "${TMPDIR:-/tmp}/ma-original-check.XXXXXXXX")"
export TMPDIR="$WORK"
export R="$WORK/originals"
python3 -B -m mirum_analysis restore --out "$R"
python3 -B -m mirum_analysis verify "$R"
export M="$R/Mirum_Cognition_Analytics/Mirum_Cognitive_Runtime_Paper_Reuse_v0.1"
export C="$R/Mirum_Cognition_Analytics/Mirum_Criticality_Reuse_v0_1"
export T="$R/tools/data_analysis/03_dynamics_timeseries"
export D="$R/Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard"
printf '%s\n' "$WORK"
```

## 2. Restore the transition and hub checks

The original observer test class fits K-means during setup. Here the inputs are the three archived fixture files. The direction in the transition file determines the expectation. Two rows have no stored input flag at the snapshot. Every comparison therefore uses the independent per-tick binary stream. The match count evaluates the recorded alignment conditional on those labels. It says nothing about independently finding the same transition ticks from scratch.

```bash
python3 -B - <<'PY'
import os, sys
from pathlib import Path
import pandas as pd
import numpy as np
root = Path(os.environ["M"])
sys.path.insert(0, str(root))
import mirum_regime_observer as reg
fixtures = root / "fixtures"
snap = fixtures / "snapshot_metrics_fullrun.csv"
s = reg.read_snapshots(snap, None, None, None, None)
events = pd.read_csv(fixtures / "phase_transition_events_fullrun.csv")
obs = reg.read_observations(fixtures / "input_flags_fullrun.csv.gz", "has_input", None)
ticks = events.tick.to_numpy()
expected = (events.type == "D->R").astype(int).to_numpy()
assert ticks.tolist() == [1260, 6060, 7020, 8880, 9180, 22560, 22980, 25500]
assert np.isin(ticks, s.endo_tick).all() and len(obs) == 29177
check = reg.exact_circular_shift_null
result = check(obs, ticks, expected)
assert result["matches"] == 8 and result["null_nonzero_circular_shifts"] == 29176
assert result["null_greater_or_equal"] == 155
assert result["p_one_sided_exact_with_identity_correction"] == 156 / 29177
assert check(obs, ticks, 1 - expected)["matches"] == 0
assert check(obs.assign(control_state=1), ticks, expected)["matches"] == 4
try:
    check(obs[obs.endo_tick != 200], ticks, expected)
except ValueError as error:
    assert "gap-free" in str(error)
else:
    raise AssertionError("A gap was accepted")
permuted = Path(os.environ["WORK"]) / "unsorted.csv"
pd.read_csv(snap).sample(frac=1, random_state=17).to_csv(permuted, index=False)
aligned = reg.read_snapshots(permuted, None, None, None, None)
np.testing.assert_allclose(s.adc_hellinger_from_previous[1:],
                           aligned.adc_hellinger_from_previous[1:])
metrics = reg.hub_recurrence_and_fisher(snap, 50, 0.6)
assert metrics["hubs"]["far_recurrences"] == 17
assert metrics["hubs"]["largest_recurrence_separation_endo_ticks"] == 6480
assert abs(metrics["hubs"]["mean_adjacent_jaccard"] - 0.11698931447461929) < 1e-12
assert 3.0 < metrics["adc_territory_distribution"]["early_over_late_ratio"] < 3.5
print(len(s), len(obs), result, metrics)
PY
```

## 3. Criticality, matched surrogates and clock evidence

Use the first 1,024 contiguous historical ticks. The dashboard recording contains repeated native ticks later in the file. Check the native coordinate before fitting and keep one segment. This extraction copies the original header and rows. It excludes the subsequent data. The explicit import root for the clock command supplies the archived logging reader, without starting the runtime.

```bash
python3 -B "$C/tests/test_probe.py"
python3 -B - <<'PY'
import csv, os, zipfile
from pathlib import Path
p = Path(os.environ["WORK"]) / "segment.csv"
with zipfile.ZipFile(Path(os.environ["D"]) / "inputs/legacy_observations.zip") as z:
    with z.open("data/timeseries_core.csv") as source:
        p.write_bytes(b"".join(source.readline() for _ in range(1025)))
with p.open() as f:
    ticks = [int(r["t"]) for r in csv.DictReader(f)]
assert ticks == list(range(316741, 317765))
PY
python3 -B "$C/mirum_criticality_probe.py" --input "$WORK/segment.csv" \
    --signal-column firing_var --endo-tick-column t --seed 0 \
    --output-json "$WORK/probe.json" > "$WORK/probe.stdout"
python3 -B "$C/iaaft_ensemble.py" --input "$WORK/segment.csv" \
    --signal-column firing_var --endo-tick-column t \
    --start-endo-tick 316741 --end-endo-tick 317764 \
    --null-count 19 --seed 91332 --iaaft-iterations 100 \
    --output-json "$WORK/ensemble.json" > "$WORK/ensemble.stdout"
PYTHONPATH="$R/Mirum_Pulse_Study/mirum" python3 -B "$T/verify_endogenous_clock.py" \
    --input "$WORK/segment.csv" --out-dir "$WORK/clock" \
    --epoch-boundaries 317080,317420
python3 -B - <<'PY'
import json, os
from pathlib import Path
work = Path(os.environ["WORK"])
probe = json.loads((work / "probe.json").read_text())
nulls = json.loads((work / "ensemble.json").read_text())
assert probe["n_endo_ticks"] == nulls["n_endo_ticks"] == 1024
assert nulls["null_count"] == 19
assert nulls["source_sha256"] == probe["source_sha256"]
assert nulls["tests"]["n_avalanches"]["original"] == probe["original"]["n_avalanches"]
assert probe["original"]["n_avalanches"] == 21
assert probe["original"]["maximum_duration_endo_ticks"] == 66
assert nulls["tests"]["n_avalanches"]["null_median"] == 15
for rel, count in [("F8_02_tick_durations.csv", 1023), ("sie_v2/sie_v2_cycle_metrics.csv", 204),
                   ("sie_v2/sie_v2_window_metrics.csv", 15)]:
    with (work / "clock" / rel).open() as f:
        assert sum(1 for _ in f) == count + 1
print(probe["original"], nulls["tests"]["n_avalanches"])
print(sorted(str(p.relative_to(work)) for p in (work / "clock").rglob("*") if p.is_file()))
PY
```

## 4. Check tick ingestion and H against known values

Use a two-tick control to distinguish coverage, the scalar H calculation and the selection of the SIE v2 reward. The input includes both UTE count fields expected by this historical ingester. Fresh outputs are important because the archived scripts can overwrite specified destinations.

```bash
cat > "$WORK/events.jsonl" <<'JSON'
{"msg":"tick","t":10,"avg_weight":0.125,"active_synapses":16,"connectome_entropy":0.75,"b1_value":5,"omega_mean":-3,"a_mean":1,"ute_in_count":2,"ute_text_count":0,"sie_v2_reward_mean":0.1,"sie_total_reward":0.9}
{"msg":"tick","t":11,"avg_weight":0.25,"active_synapses":20,"connectome_entropy":1.5,"b1_value":10,"omega_mean":1,"a_mean":3,"ute_in_count":0,"ute_text_count":0,"sie_v2_reward_mean":0.2,"sie_total_reward":0.8}
JSON
python3 -B "$R/tools/data_analysis/01_ingest/00_build_tick_table_core.py" \
    --events "$WORK/events.jsonl" --out_csv_gz "$WORK/core.csv.gz"
python3 -B "$T/derive_h.py" --input "$WORK/core.csv.gz" --output "$WORK/h.csv"
python3 -B - <<'PY'
import csv, os
from pathlib import Path
with (Path(os.environ["WORK"]) / "h.csv").open() as f:
    rows = list(csv.DictReader(f))
keys = ["H", "H_topo", "F", "diss_frac", "sie_reward"]
result = [[float(row[k]) for k in keys] for row in rows]
assert result == [[2.0, 2.05, 1.25, 0.75, 0.1], [5.0, 5.1, 3.5, 0.25, 0.2]]
print(result)
PY
python3 -B -m mirum_analysis verify "$R"
```

## 5. Optional historical whole-run check

Export `ARCHIVE` as the absolute path of the original tools ZIP with `export ARCHIVE=/path/to/Mirum_Analysis_Tools-20261213-185642.zip`. Only the compressed scalar table is needed. The script checks its original SHA-256. This larger recording is external so the library does not duplicate the historical dataset.

```bash
python3 -B - <<'PY'
import os, hashlib, zipfile
from pathlib import Path
with zipfile.ZipFile(os.environ["ARCHIVE"]) as z:
    data = z.read("Analysis_Tools/vdm_data_analysis/bundles/"
                  "vdm_four_proofs_fullrun_pack_v2/tables/tick_table_full.csv.gz")
assert hashlib.sha256(data).hexdigest() == "af6ea8ea187f1f9e3a293ac8ffc9365bd2945af18114fdfc91d76c01f8b3b636"
(Path(os.environ["WORK"]) / "full.csv.gz").write_bytes(data)
PY
python3 -B "$T/derive_h.py" --input "$WORK/full.csv.gz" --output "$WORK/full-h.csv"
python3 -B - <<'PY'
import csv, gzip, os
from pathlib import Path
w = Path(os.environ["WORK"])
total = accepted = 0
with gzip.open(w / "full.csv.gz", "rt") as raw, (w / "full-h.csv").open() as results:
    measured = csv.DictReader(results)
    for r in csv.DictReader(raw):
        total += 1
        if not r["avg_weight"] or not r["active_synapses"] or float(r["active_synapses"]) <= 0:
            continue
        d = next(measured)
        h = float(r["avg_weight"]) * float(r["active_synapses"])
        assert r["t"] == d["t"]
        assert round(h, 6) == float(d["H"])
        assert round(h - float(r["connectome_entropy"]), 6) == float(d["F"])
        accepted += 1
    assert next(measured, None) is None
assert total == 29177 and accepted == 28993
print(total, accepted, total - accepted)
PY
python3 -B -m mirum_analysis verify "$R"
```
