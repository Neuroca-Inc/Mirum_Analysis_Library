# Scalar dynamics, complexity and structural regimes

Use this panel to find the time scales of an observable, compare its temporal organization with shuffled traces, and locate changes in a recorded regime. All calculations run on observations. They never write to the runtime, an engram or the source data.

## Start with an explicit signal

Set `SRC` to the extracted `Analysis_Tools` directory. The following command reads the first calibrated interval from the original VDM recording. The upper bound is exclusive.

```sh
python -m mirum_analysis run "$SRC/vdm_data_analysis/bundles/vdm_four_proofs_fullrun_pack_v2/tables/tick_table_full.csv.gz" \
  --only dynamics --signals firing_var --start 0 --stop 8248 -o first_firing_interval
```

For an in-memory Mirum trace, use one run and one experimental arm. Exact keys keep each original source name visible.

```python
from mirum_analysis.ingest import read_ticks
from mirum_analysis.dynamics import analyze, analyze_signals
from mirum_analysis.dynamics_core import surrogate_controls

rows = read_ticks("ticks.csv")
panel = analyze(rows, seed=0)
print(panel["warnings"])
print([row["signal"] for row in panel["tables"]["signals"]])

# For a file carrying the original firing_var field
report = analyze_signals(rows, ["firing_var"], seed=0, max_ticks=None)
signal = report["tables"]["signals"][0]
print(signal["start_tick"], signal["end_tick"], signal.get("psd_beta"))

# Use the same complete support for each member of a larger control ensemble.
a, b = signal["start_tick"], signal["end_tick"]
series = [r["firing_var"] for r in rows if a <= r["tick"] <= b]
if signal["status"] == "ok":
    trials = surrogate_controls(series, seed=0, replicates=16)
```

`analyze` inspects up to 32,768 input rows and eight scalar signals. It prefers varying native fields including firing variance, pulse spikes, connectome entropy, cycle complexity, void-traversal entropy, SIE gate, rewards and valence. Other numeric fields follow in sorted order. Auxiliary structural and cognitive measures can use additional fields present in the run. `analyze_signals` limits all measurements to the exact selected fields and retains epoch boundaries. Use `max_ticks=None` for full support, or select shorter intervals for bounded memory. Ingestion and explicit selection preserve the original order. Ticks must be strictly increasing integers. Lags count units of the selected axis. A historical row index such as `tick_idx` measures records, even when the native tick appears twice.

## Read the evidence

| Output | Measurement and interpretation |
| --- | --- |
| `signals` | Each row gives total finite support, number of continuous runs, included tick bounds, omitted count, moments, lag-one covariance divided by total squared deviation, spectral peak and entropy, scaling estimates, and excursion statistics. Deep measurements use the earliest longest uninterrupted finite run. |
| `segments` | For a fragmented field, each run of at least 16 samples gets a separate spectrum, up to the 64 longest runs. Missing, nonfinite or numerically unsafe magnitudes outside zero or 10⁻¹²⁰ through 10¹²⁰ split support. Nothing is interpolated. |
| `windows` | Each complete 512-tick window at stride 64 reports the mean, dispersion, normalized ordinal entropy, normalized LZ76 complexity of values above the window mean, spectral concentration, and Hellinger distance from the immediately preceding disjoint 512 ticks in 16 equal-width bins on the run's range. At most 64 windows are retained, spread across the grid. Adjacent windows overlap by 87.5%. Bin membership near boundaries is sensitive to tiny perturbations. |
| `multiscale` | Mean within disjoint blocks of 1–30 samples, then normalized ordinal entropy. Each scale needs 30 complete blocks. Order 5 has 120 possible patterns, so sparse coarse scales can depress the estimate. |
| `avalanches` | The ten largest strict runs above the selected field's 75th percentile, ranked by summed excess. Inclusive tick bounds and edge censoring are recorded. An excursion of a gate or reward signal has that channel's interpretation. |
| `controls` | The first 4,096 samples or the entire shorter run, with a minimum of 128 varying samples. Compare each seeded surrogate to the **observed row in this same table**. Independent shuffling preserves amplitudes, 32-tick block shuffling preserves within-block order and leaves a partial tail in place, and 100 IAAFT iterations preserve the empirical marginal while approximating Fourier amplitudes. Inspect the relative error of centered FFT magnitudes before treating spectra as matched. One surrogate per kind supports descriptive comparisons. |
| `state_segments`, `recurrence`, `recurrence_peaks` | Supplied PC1–PC3 or a standardized scalar projection from entropy, complexity, firing variance, unique visits, active edges and reward. Complete samples calibrate the axes. For each of up to eight longest continuous segments of at least 50 points, score Euclidean distance ≤ 0.5 in three standardized PCs at lags 1–600. Each rate carries its valid pair count. A 50,000-pair random baseline uses the F13 convention, allowing self-pairs. For lags from 10 onward retain up to 15 local peaks at prominence ≥ 0.01, separated by at least eight. Long lags with few pairs are fragile. |
| `pca_loadings`, `return_cells` | A computed three-dimensional projection requires rank ≥ 3. Loading signs are chosen so the largest absolute loading is positive. In the global 32×32 PC1/PC2 grid, count same-cell returns at lags 20–200. Compare the share of returns in the ten most revisited cells to the share of time in the ten most occupied cells. The two cell sets can differ. |
| `correlation_integral` | Scalar D₂ proxy from complete entropy, complexity and firing variance triples. A seeded draw of 50,000 distinct-index pairs with replacement across draws provides a distance CDF at 24 geometric radii, from the 2nd to the 75th positive-distance percentile. Fit a log-log slope where 0.005 < C < 0.7 at five or more radii. Interpret within this observable embedding. |
| `basins`, `basin_dwells` | For snapshots carrying neuron count, edge count and outgoing degree Gini, partition standardized edge count and Gini into two groups and label the higher edge center dense. Each change is bracketed by the two observed ticks. This diagnostic imposes a two-group partition. Check whether a size change or resource schedule explains the partition. |
| `epci` | Retrospective event complexity from a 256-tick interval starting at a text-emission count ≥ 20 with at least 128 ticks between accepted starts. Flatten the seven channels in tick-major order after thresholding full-record z scores at +2. Compare normalized LZ76 to at most 200 seeded reference windows that start with zero emissions, contain no threshold event, and avoid accepted response windows. Overlapping windows and retrospective calibration limit inference. |

Absent channels leave optional tables unavailable. For ePCI the seven channels in order are connectome entropy, cycle complexity, firing variance, active synapses, unique void visits, SIE-v2 reward mean and novelty. The event trigger is specific to historical text observations. For motor contingencies, select the actual command, input and feedback channels in a matched intervention.

### Calibration details

Welch uses one sample per axis unit, periodic Hann windows, segment length up to 1,024 ticks, 50% overlap and per-segment constant detrending. The dominant period is the inverse of the strongest positive-frequency bin. A peak in the first bin may represent drift. Spectral entropy divides Shannon entropy by the log of the positive-frequency bin count. The PSD exponent is the negative log-power versus log-frequency slope at 0.005–0.15 cycles per tick, requiring ≥ 128 ticks and ≥ 3 positive bins in band. First-order DFA uses 17 rounded log scales from 7 to the lesser of 2,048 and a quarter of the run. Permutation entropy uses stable temporal ordering for ties, order five, delay one, and normalization by log(5!). LZ76 uses an overlapping history and normalizes the phrase count by log₂(n)/n. Its finite-sample value can exceed one.

For size and duration, the tail estimate uses the historical continuous approximation with at least 50 observations per candidate cutoff. Duration cutoffs start at three. The cutoff minimizes the original right-step empirical CDF discrepancy. The default search examines at most 128 evenly spaced eligible cutoffs by rank. For an exhaustive fit call `dynamics_core.tail_fit(values, candidate_limit=None)`. Tail rows expose eligible and examined counts. Censoring, discrete durations, threshold dependence and cutoff selection all affect the result. A claim of criticality needs separate model comparison and sensitivity checks. A claim of learned behavior needs retained, action-specific behavior with controls.

## Original instruments and changes

Paths are relative to the dated source collection. `MC` below means `Mirum_Cognition_Analytics` and `TS` means `tools/data_analysis/03_dynamics_timeseries`.

| Source | SHA-256 prefix | Reused definition or explicit change |
| --- | --- | --- |
| MC/Mirum_Criticality_Reuse_v0_1/mirum_criticality_probe.py | 38c5fc804108ef18 | Welch band, threshold excess, tails, seeded IID, blocks and IAAFT. The automatic report caps the control prefix and cutoff count. |
| MC/Mirum_Cognitive_Dashboard/dashboard_engine.py | 0f96319bb64210d5 | LZ76, ordinal entropy, window geometry, DFA, multiscale, PCA, D₂ and ePCI. The new implementation excludes incomplete support, draws bounded D₂ pairs, and screens reference windows for threshold crossings. |
| MC/Mirum_Cognitive_Runtime_Paper_Reuse_v0.1/mirum_regime_observer.py | dfd41e219358da0a | Standardized edge count and outgoing Gini. Four deterministic extrema starts replace the randomized two-centroid initialization. |
| TS/02_four_proofs.py | 270c070b1702124c | Strict excess episodes and Hellinger distance. Here the distance compares successive scalar histograms. |
| TS/endogenous_clock_metrics.py | a14a83618168dbfb | Windowed frequency and spectral concentration. This panel uses Welch normalization. |
| TS/f13_state_space_recurrence.py | a0440a95b9c928be | Three-PC lag recurrence, peak prominence and PC1/PC2 return cells. The present calculation splits at missing ticks and at supplied epoch changes. The numeric reader omits text labels. For historical epochs, pass `epoch` in each Python row as in the archived replay test. |

### Reproduce the checks

```sh
MIRUM_ANALYSIS_SOURCE="$SRC" python -m unittest discover -s tests -p 'test_dynamics.py' -v
```

The original 29,177-row compressed VDM table has SHA-256 `af6ea8ea187f1f9e3a293ac8ffc9365bd2945af18114fdfc91d76c01f8b3b636`. Full-support control calls reproduce the saved criticality calibrations on the two indicated intervals, inclusive. Both the shuffle counts and the affected interval matter.

| Historical firing variance | Observed β | Observed episodes | Longest | IID episodes | Block episodes | IAAFT episodes |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 0–8,247 | 1.198050 | 128 | 116 | 1,553 | 172 | 880 |
| 8,264–16,504 | 1.036648 | 134 | 108 | 1,555 | 179 | 113 |

The first segment's IAAFT β was 0.008677 against 1.198050 observed. Its spectral mismatch makes a phase-only explanation unsafe. The middle segment's corresponding values were 1.050403 and 1.036648.

The 485 archived snapshots reproduce all eight structural transitions at ticks 1,260, 6,060, 7,020, 8,880, 9,180, 22,560, 22,980 and 25,500. The first two Aura epochs reproduce 1,200 lag rates and 9,815 and 25,440 same-cell returns. Two gaps in the third epoch require three separate time segments.
