# Which clock fits a repeating signal?

This instrument compares a sinusoid indexed by endogenous ticks with a sinusoid indexed by the recorded elapsed time. Every comparison uses the same observations and trial cycle counts on both clocks. A separate fixed-period check can replay a previously reported estimate.

```sh
python -m mirum_analysis run "$RUN" --only periodicity --signals sie_v2_valence_01,sie_gate,pulse_spikes --seed 0 -o "$OUT/clock"
```

## Test one proposed period

Use one complete stretch of ticks. Supply an independently chosen period in the units of the coordinate and a prefix length long enough to resolve it. The coefficients fitted on that prefix stay fixed during the later observations. For a comparison against ticks, use `clock="tick"` with a period in ticks.

```python
from mirum_analysis import load
from mirum_analysis.periodicity import analyze, check_period

rec = load("ticks.csv")
bounds = [s["first_tick"] for s in rec.segments]
signal = "sie_v2_valence_01"
print(analyze(rec.rows, signals=[signal], boundaries=bounds, seed=0)["tables"]["comparison"])
# Here the proposed cycle spans 50 seconds and ts measures seconds.
print(check_period(rec.rows, signal, 50., clock="ts",
                   fit_rows=len(rec.rows) // 2, boundaries=bounds))
```

## How to read the output

- Use `coverage` to check which rows participated. Each signal splits at session boundaries, missing values, nonpositive time intervals and skipped ticks. A continuous run of at least 32 observations is partitioned into similar-sized windows of at most 384 samples. Constant windows are excluded. At most four windows per signal are selected, distributed from first to last. Use `--start` and `--stop` to inspect another section.
- Without an explicit list the program picks up to three varying channels, prioritizing SIE v2 valence, gate and pulse activity. Explicit selection accepts up to eight. The analyzer selects one numeric time column with greatest positive interval coverage. Equal coverage favors `wall_time_s`, then `ts`, then `run_elapsed_s`. Verify the unit is seconds. The analyzer never fabricates wall time from a requested runtime speed.
- In Python pass `boundaries=[s["first_tick"] for s in recording.segments]` to `analyze` or `check_period` for multisegment input. The CLI passes boundaries automatically. Fixed-period evaluation requires one continuous interval. It returns R² relative to each interval's own mean. Negative evaluation scores indicate that the fixed prediction missed that baseline.
- The sine model fits an intercept and both sine and cosine at each frequency. The matched grid ranges from max(2, tick span / 120) to tick span / 5 cycles, with steps no larger than one quarter cycle. Phase is relative to the left edge. `constant_dt_r2` equals tick R² because scaling by median interval changes the reported period's units only. When interval coefficient of variation falls below 10⁻⁶ the axes are treated as equivalent and clock-discrimination controls return null.
- Peak concentration is the length of the mean unit phase vector at local maxima, with at least two peaks. Peaks need a quarter standard deviation of local prominence in a five-tick neighborhood and separation of at least five ticks. Peak concentration uses the fitted period on the same data.
- Each control refits the entire grid with 39 seeded draws. `dt_shuffle_wall_p_ge` reorders recorded intervals while holding the signal fixed. Signal permutation destroys serial order on each clock. Circular shifts preserve cyclic ordering and test the absolute R² gap. The shift control can be conservative for a narrow-band oscillator, since changing phase alone may leave both fits strong. Empirical tail ranks use (1 + exceedances including ties) / 40. They describe one search window with coarse resolution and carry no correction across windows or channels. The CLI option `--null-draws` applies to flow.
- Source methods come from `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/{clock_alignment_nulls,sie_periodicity_scan}.py`. The port uses matched search ranges, explicit clock coverage, two extra signal controls and bounded windows. Its discovery grid differs from the historical full-run search. The fixed-period API provides exact replay of the reported coordinates.

The controls exercise tick-synchronous and time-synchronous signals on the same irregular sampling schedule, direct least squares, omitted observations, session boundaries, stable sampling and forward scoring.
