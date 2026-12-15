# Scaling across observation lengths

Use `scaling` to measure how changing the estimator or the observation interval changes the measured slope and burst counts. The two estimators share the same samples in every row. A single 900-tick slice of a long recording can differ substantially from the full recording.

```python
from mirum_analysis import load, scaling
data = load("ticks.csv")
result = scaling.analyze(data.rows, seed=0)
for row in result["tables"]["windows"]:
    print(row["signal"], row["window"], row["events"], row["beta_Hann"], row["beta"])
```

## Signals and clock

Each signal keeps its recorded units. `firing_var` is the historical scalar variability proxy. The recovered implementation computes variance of connectome state W. A recorded spike count requires a separate channel such as `pulse_spikes`. `active_edges` counts connections. Compare like signals across runs and check the producer before interpreting a difference. The historical tick table alone cannot identify its producer commit.

The [acquisition standard](standard.md) selects ordered rows. The module requires ascending integer ticks and a nonnegative integer seed. Gaps, missing or nonfinite signal values and absolute amplitudes above 10¹⁰⁰ split each channel independently. Only varying stretches of at least 128 consecutive samples qualify. Up to four longest qualifying stretches per channel are analyzed, earlier first for ties. `coverage` gives observed finite samples, segment counts, selected counts, samples used and samples omitted. Missing channels have no row. Unsupported inputs produce warnings and empty tables. The instrument never fills a gap.

## Reading the windows

The fields `start_tick` and `end_tick` are inclusive. `full` covers the selected stretch. `trailing_900` covers the final 900 ticks whenever the stretch is longer. A stretch of exactly 900 ticks uses its full row. If a `firing_var` stretch spans at least 1,800 ticks, `block_900` rows start at its first sample and advance in 900-tick steps. A trailing row can coincide with the last full block. Count it once when aggregating. Constant comparison rows are omitted with a warning.

| Field | Definition |
|---|---|
| `beta_Hann` | Historical whole-window fit. Demean the sequence, apply a symmetric Hann window, then fit the log periodogram between 0.002 and 0.1 cycles per tick inclusive, with at least ten positive bins. |
| `beta` | Mirum probe fit. SciPy Welch with periodic Hann windows of min(1024, length), constant detrending in each segment, half overlap, mean power, 0.005 to 0.15 cycles per tick inclusive and at least three positive bins. |
| `beta256` | Welch sensitivity check using min(256, length) per segment. |
| `welch_segments` | Number of segments contributing to `beta`. A 900-tick window contributes one. |
| `threshold`, `events`, `longest` | Within-window 75th percentile by linear interpolation, count of maximal consecutive runs strictly above it, and longest duration in ticks. Include partially observed runs at either endpoint. Censor flags mark those endpoints. |
| `duration_ge3` | Number of events lasting at least three ticks, an upper bound on support for the duration fit. |
| `alpha_Hann_pack`, `duration_alpha_Hann_pack` | Historical size and duration estimates with each sample median as lower cutoff. Report cutoff and retained counts even when a slope is undefined. |
| `size_alpha`, `duration_alpha` | Probe estimates. Choose the eligible observed cutoff with smallest right-step empirical CDF discrepancy from a continuous power law. Require at least 50 observations at or above cutoff and at least three ticks for a duration cutoff. See `n_S`, `n_T` and corresponding `xmin` fields. |

Both spectral slopes use the negative least-squares slope of log power against log frequency. Size sums each event's excess above threshold in signal units times ticks. For both tail methods the exponent is 1 + n / Σ log(x / xmin), including ties. This continuous approximation also applies to integer durations for historical comparability. A null estimate indicates inadequate support, a degenerate denominator or a documented limit. A fitted exponent alone cannot establish a scaling law or identify its mechanism.

## Controls and selection

Each window starts its own NumPy default generator at `seed`. Controls in generation order are one complete permutation, one permutation of complete 32-tick blocks with the remainder fixed, and one 100-iteration IAAFT surrogate preserving the empirical distribution and approximating the spectrum. See [dynamics](dynamics.md) for surrogate interpretation. For 900-tick windows the first permutation and 499 more from seed 71041 + seed yield a central 95% reference range and a count of Welch slopes at least as large as observed. `iid_draws` counts finite slopes in this range calculation only. Other lengths can have one permutation without a range. These controls share randomness across matched windows.

For each qualifying stretch of at least 1,800 ticks, `scan` summarizes 900-tick placements of `firing_var`. Each placement recomputes the threshold. Each column gives its own marginal quantiles at 0, 2.5, 50, 97.5 and 100 percent. The rows describe placement sensitivity. Their columns can come from different windows, and overlapping placements share samples. See `possible`, `samples` and `valid_beta` for denominators. Constant windows count toward events and have undefined spectral slopes.

The block and rolling budgets are respectively 16 and 16,384 positions divided equally across selected long stretches. When a budget binds the positions are evenly spaced, rounded down and flagged. The rolling scan processes batches of at most 64 positions. Full-window controls are skipped above 16,384 samples. Exact cutoff search is skipped above 2,048 bursts. Median cutoffs and observed spectra remain available. These are analysis costs only. No operation changes the recording or runs the model.

## Controls

Temporary synthetic recordings exercise equality at the threshold, censored boundary events, disjoint support and independent slope estimates. The two historical algorithm sources are identified by SHA-256.

| Reference | SHA-256 |
|---|---|
| Historical `vdm_four_proofs_pack/scripts/run_four_proofs.py` | `512819b3ae2aee2c82b36fc6b5c52bb8e49e5e2708fd5b0062bbdd4819e0f49a` |
| `Mirum_Criticality_Reuse_v0_1/mirum_criticality_probe.py` | `38c5fc804108ef18211ed37359ef6ba7d8751ca50a61d4f49bff551ca1258fb7` |
