# Which clock fits a repeating signal?

This instrument compares a sinusoid indexed by endogenous ticks with a sinusoid indexed by the recorded elapsed time. Every comparison uses the same observations and trial cycle counts on both clocks. A separate fixed-period check can replay a previously reported estimate.

```sh
python -m mirum_analysis run "$MIRUM/verification/reference" --only periodicity \
  --signals sie_v2_valence_01,sie_gate,pulse_spikes --seed 0 -o results/clock_check
```

### Historical replay on Aura

In the supplied collection, set `AURA` to `vdm_data_analysis/Aura_VDM/aura_analysis_bundle`. The data file is `data/packages/tick_table_full.csv.gz`, SHA-256 `525c957827b89ec7964ea832f6ffbdeaa6f63427dd3b582ea171c6594cdb6911`. The recorded benchmark appears in `tables/sie_v2_scan_summary.csv` and in D2.3 of `Aura_Distinction_Inventory_v0.7.md`.

```python
import csv
import os
from pathlib import Path
from mirum_analysis import load
from mirum_analysis.periodicity import analyze, check_period

root = Path(os.environ["AURA"])
recording = load(root / "data/packages/tick_table_full.csv.gz")
rows = recording.rows
signal = "sie_v2_valence_01"
with (root / "tables/sie_v2_scan_summary.csv").open() as f:
    ref = next(csv.DictReader(f))
for clock, key, score in [("ts", "fit_period_s", "fit_r2_time"),
                           ("tick", "fit_period_ticks", "fit_r2_tick")]:
    result = check_period(rows, signal, float(ref[key]), clock=clock)
    assert abs(result["fit_r2"] - float(ref[score])) < 1e-10
print(check_period(rows, signal, 50., clock="ts", fit_rows=382))
print(analyze(rows, signals=[signal], seed=0)["tables"]["comparison"])
```

The complete historical series has 1,531 ticks from 15,925 through 17,455. Re-evaluating the two reported periods recovered both source scores within 8 × 10⁻¹⁶.

| Coordinate | Period in source | Recorded R² | Recomputed R² |
| --- | ---: | ---: | ---: |
| Recorded seconds | 49.9839968 | 0.7781314 | 0.7781314 |
| Tick index | 25.9081816 | 0.0962978 | 0.0962978 |

As a sensitivity check, fix the period at 50 seconds. Fit the offset, phase and amplitude on the first 382 samples. Keeping those coefficients fixed gives R² of 0.77352 on the remaining 1,149 samples. This split is retrospective because the period was already known from the full recording. The result characterizes the timing of this historical trace. Identifying the source of that timing requires inspecting runtime clock inputs or changing execution cadence under controlled conditions.

The independent window scan gave these results. Each fit used only its own window.

| Ticks | Wall period (s) | Wall R² | Tick R² | Shuffled intervals, upper tail | Circular shift, absolute difference tail |
| --- | ---: | ---: | ---: | ---: | ---: |
| 15,925–16,306 | 49.813 | 0.7292 | 0.2118 | 0.025 | 0.075 |
| 16,307–16,689 | 49.871 | 0.7851 | 0.1425 | 0.025 | 0.025 |
| 16,690–17,072 | 50.114 | 0.8515 | 0.3945 | 0.025 | 0.025 |
| 17,073–17,455 | 49.799 | 0.6982 | 0.3996 | 0.025 | 0.025 |

The same instrument on Mirum v0.6.0-rc.1 `verification/reference` read the two sessions separately. Across all 1,000 ticks it retained 998 valid adjacent wall intervals. For `sie_v2_valence_01`, wall R² minus tick R² was +0.0338, +0.0037, −0.0354 and −0.0280 on windows 0–299, 300–599, 600–899 and 900–999. A single clock had no uniform advantage in these windows. The two releases differ in runtime and measurement context. In particular, these shorter windows have a different range of resolvable periods. This comparison cannot settle whether the historical 50-second phenomenon persists.

### How to read the output

- Use `coverage` to check which rows participated. Each signal splits at session boundaries, missing values, nonpositive time intervals and skipped ticks. A continuous run of at least 32 observations is partitioned into similar-sized windows of at most 384 samples. Constant windows are excluded. At most four windows per signal are selected, distributed from first to last. Use `--start` and `--stop` to inspect another section.
- Without an explicit list the program picks up to three varying channels, prioritizing SIE v2 valence, gate and pulse activity. Explicit selection accepts up to eight. The analyzer selects one numeric time column with greatest positive interval coverage. Equal coverage favors `wall_time_s`, then `ts`, then `run_elapsed_s`. Verify the unit is seconds. The analyzer never fabricates wall time from a requested runtime speed.
- In Python pass `boundaries=[s["first_tick"] for s in recording.segments]` to `analyze` or `check_period` for multisegment input. The CLI passes boundaries automatically. Fixed-period evaluation requires one continuous interval. It returns R² relative to each interval's own mean. Negative evaluation scores indicate that the fixed prediction missed that baseline.
- The sine model fits an intercept and both sine and cosine at each frequency. The matched grid ranges from max(2, tick span / 120) to tick span / 5 cycles, with steps no larger than one quarter cycle. Phase is relative to the left edge. `constant_dt_r2` equals tick R² because scaling by median interval changes the reported period's units only. When interval coefficient of variation falls below 10⁻⁶ the axes are treated as equivalent and clock-discrimination controls return null.
- Peak concentration is the length of the mean unit phase vector at local maxima, with at least two peaks. Peaks need a quarter standard deviation of local prominence in a five-tick neighborhood and separation of at least five ticks. Peak concentration uses the fitted period on the same data.
- Each control refits the entire grid with 39 seeded draws. `dt_shuffle_wall_p_ge` reorders recorded intervals while holding the signal fixed. Signal permutation destroys serial order on each clock. Circular shifts preserve cyclic ordering and test the absolute R² gap. The shift control can be conservative for a narrow-band oscillator, since changing phase alone may leave both fits strong. Empirical tail ranks use (1 + exceedances including ties) / 40. They describe one search window with coarse resolution and carry no correction across windows or channels. The CLI option `--null-draws` applies to flow.
- Source methods come from `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/{clock_alignment_nulls,sie_periodicity_scan}.py`. The port uses matched search ranges, explicit clock coverage, two extra signal controls and bounded windows. Its discovery grid differs from the historical full-run search. The fixed-period API provides exact replay of the reported coordinates.

The planted controls in `tests/test_periodicity.py` distinguish a 20-tick signal from a signal with ten cycles in the same irregular observation interval. The respective wall-minus-tick R² values were −0.2335 and +0.2385. Run `python -m unittest discover -s tests -p test_periodicity.py -v` for the controls, a direct least-squares cross-check, session and missing-data checks, stable sampling, and forward scoring.
