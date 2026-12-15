# Mirum | Cognitive Dynamics Dashboard

**A complete, runnable, read-only dashboard reconstructed from the February 2026 complexity-metric dashboard research.**

## Open the original research dashboard now

Open `MIRUM_Dashboard.html` in a desktop browser. No server, internet, Python installation, or account is required to **view the bundled historical recording**. The single HTML contains the plotting engine, archived 15,040-tick data, computed windows, original metric tables, and embedded research figures. All seven views are interactive:

1. **Overview**: six-metric sliding-window heatmap, raw values, published regime comparison, and current observation context.
2. **Runtime signals**: selectable per-tick time series, endogenous tick zoom, text-burst event anchors, and traversal resource context.
3. **Complexity & scaling**: complexity–entropy plane, multiscale permutation entropy, Welch PSD curves and slopes, DFA exponents, correlation-dimension proxy.
4. **Directed influence**: pairwise 4-channel, lag-5 Granger p-value matrices and significance-density visualization, with interactive alpha cutoff.
5. **Event-triggered EPCI**: the paper's seven-channel post-burst LZ diagnostic, event/baseline distributions, trigger timeline and methodology.
6. **State-space geometry**: PCA 2D and 3D exploration, PC time series and recurrence versus lag.
7. **Research archive**: exact analysis definitions, SHA-256 provenance, raw-data coverage, original figures and export tools.

A **run-comparison** tab appears when more than one dataset is loaded.

## Analyze another observation recording

Use a Python environment containing the scientific libraries from `requirements.txt` (no web connection is used by the dashboard):

```bash
cd Mirum_Cognitive_Dashboard
python run_dashboard.py --source /path/to/your/per_tick_telemetry.csv
```

The command creates or updates `MIRUM_Dashboard.html` **inside this dashboard directory**, never at the source path. The new analysis and the published historical reference are both selectable in the UI. Supported inputs: `.csv`, `.csv.gz`, `.jsonl`, `.jsonl.gz`, and ZIP files containing an unambiguous scalar CSV. Source file names are passed explicitly. A directory is not scanned. JSONL records may contain a one-level `metrics` or `telemetry` object.

Other examples:

```bash
# Analyze two run recordings side by side, independently.
python run_dashboard.py --source /data/before.csv --compare /data/after.csv --out comparison.html

# Pick one member of a ZIP that contains several similarly named scalar files.
python run_dashboard.py --source /data/experiment.zip --member 'results/ticks.csv'

# Use explicit column mapping, without changing the source file.
python run_dashboard.py --source /data/run.csv --mapping mapping.json

# Run a local observer, checking the explicitly named file every 30 seconds.
python run_dashboard.py --source /data/live_ticks.csv --watch 30 --port 8765 --open-browser

# Display the finished HTML on a local web server without watching a file.
python run_dashboard.py --serve --port 8765
```

`--watch` binds only to `127.0.0.1`. It checks source file modification metadata at the configured interval, recomputes a bounded retrospective view only when the source changes, and reloads the browser. It does not subscribe to, intervene in, or modify the organism's execution. `--max-rows` defaults to the last 32,768 tick rows for memory predictability. `--window` and `--stride` default to 512 and 64 for new recordings.

No behavior, control, or motor commands are issued by any component in this package.

## Input contract

A recording must contain **one scalar telemetry row per endogenous model update** and an index field (`endo_tick`, `tick_idx`, or another explicitly mapped alias). The original six windowed gauges use:

| Canonical field | Meaning |
|---|---|
| `endo_tick` | Internal discrete update index (never wall-clock elapsed seconds) |
| `connectome_entropy` | Graph distribution entropy proxy |
| `complexity_cycles` | Original cycle-count complexity proxy |
| `firing_var` | Firing variability (PE/LZ input) |
| `vt_unique` | Unique traversal visits |
| `phase` | Observed regime annotation (optional) |

Granger needs **all four** numeric channels (`connectome_entropy`, `complexity_cycles`, `firing_var`, `vt_unique`). EPCI additionally needs `active_synapses`, `sie_v2_reward_mean`, `sie_novelty`, plus `text_emissions` or an explicitly selected `--event-column`.

Additional available columns include `active_edges`, `vt_visits`, `vt_walkers`, `sie_td_error`, `omega_mean`, and `exo_timestamp_utc`. Missing channels appear as unavailable rather than fabricated zeros. A `--mapping` file is an ordinary JSON dictionary from *canonical names* to the incoming columns, e.g.:

```json
{"endo_tick":"update_number","firing_var":"firing_variance","vt_unique":"unique_visits"}
```

The observer retains absolute UTC timestamps only as source metadata and never inserts any exogenous elapsed-clock measurement into Mirum's evolution. Unlike the older paper, new recordings always use **endo_tick** for measurements.

If current runtime output consists of multiple heterogeneous event streams rather than a coherent scalar-per-tick table, produce an explicit read-only scalar extraction upstream. Do not interpret sparse event counts as entire missing tick states.

## What matches the research

| Measurement | Instrument parameters |
|---|---|
| Permutation entropy | Bandt–Pompe, 5-point stable ordinal patterns, delay 1, normalized by log(5!) |
| Windowed LZ | Original LZ76-style parser, firing variance thresholded by local z > 0; normalized `c(n) log2(n) / n` |
| Granger density | Four original scalar channels, pairwise SSR-F Granger at lag 5; original alpha = 0.01 |
| EPCI | Seven original scalar channels, run-standardized z > 2, forward 256-tick windows, text-emission trigger ≥20, event separation ≥128 ticks, seeded no-text controls |
| Welch PSD | Spectral density and log-log fit per observed endogenous tick; original historical fit coefficients preserved |
| DFA | Detrended fluctuation scaling exponent per signal |
| Correlation dimension | Grassberger–Procaccia style proxy, descriptive |
| Multiscale permutation entropy | Scale-dependent ordinal entropy; historical companion bus-faithful reference is explicitly identified |
| PCA and recurrence | Historical projections and recurrence tables remain primary for the reference run; new recordings are estimated from available scalar features |

**Published vs regenerated detail**: The historical Granger results are the original published numeric tables (density 1/12 vs 9/12), not derived from a new statistical recipe. The archived EPCI paper reference reports event mean `0.047040942` and no-text baseline mean `0.045442756`. Reconstructing the event windows yields exactly the same 20-event mean, but reselecting the 200 baselines with the provided seed yields `0.045955382`. The UI preserves both readings. The paper's 228 sliding windows are retained, including one historical window with 511 measured rows caused by the source's legacy tick alignment. The original publication's PDF, archived figures and the hashed data subset are included separately for inspection.

For rapid refresh, the historically derived JSON is cached with both source-archive and dashboard-engine SHA-256 integrity pins. `--rebuild-reference` bypasses the cache and recomputes the archived data from the bundled source tables. Cache mismatch also triggers recomputation rather than an unverified result.

The initial source package's reproduction script is retained under `research/original_reproduction.py` as documentation. The new observer never executes that script implicitly. Its previous scratch-path writes are deliberately avoided.

## Scope and performance

This is a research **instrument**, not a control system or cognitive quality score. More Granger-significant edges, entropy, or LZ complexity do not automatically mean more cognition. The historical regimes are **unequally sampled** (579 vs 14,461 ticks), and traversal resources changed; monitor them when interpreting apparent improvement. Real demonstrations of improved cognition also need behavior-linked evidence outside this historical dashboard, not reinterpretations of generic scalar activity.

New-run Granger, correlation-dimension and EPCI computations operate only on the explicitly selected bounded recording, with no search of the repository or live organism state. New-run EPCI normalization is retrospective over the loaded recording, which is appropriate for descriptive observation but *not* a strictly causal online forecast. The watch mode recomputes when a file changes; it does not claim to predict future activity.

## Reproducibility and tests

```bash
python -m pytest -q tests
python run_dashboard.py
```

All outputs are independently checkable. Each generated HTML includes measurement provenance and supports exports of its current analysis and per-window CSV. This project is kept independent of the actual `vdm_rt` working tree and does not require a runtime checkout.
