# Cognitive dynamics

The optional bridge reads one scalar recording and returns plot-ready rows in memory. It reuses the Mirum Cognitive Dashboard Python engine. No historical inputs or figures are needed.

```python
from mirum_analysis.cognitive import cognitive

tables = cognitive("ticks.csv", window=512, stride=64)
print(tables["windows"][0])
```

Use Python 3.11+, NumPy 1.26+, SciPy 1.11+ and pandas 2+. Install statsmodels 0.14+ for Granger tests. Missing statsmodels produces a warning when all four channels are present. Other views still run.

## Inputs

Use CSV or JSONL, optionally gzip-compressed. JSONL accepts one nested `metrics` or `telemetry` object. For ZIP archives, pass the exact relative path using `member="analysis/ticks.csv"`. Automatic selection uses the unique CSV with the most matching Granger channels. The reader loads an entire selected ZIP member into memory before processing. For large tables prefer a standalone CSV or JSONL.

The last `max_rows` observations are analyzed, by default 32,768. A longer input raises a warning. Supply a single consecutive integer clock in recorded order. The clock priority is endo_tick, tick, t, tick_idx, step, update_index. Pass --clock explicitly to resolve disagreement or use a deliberate row clock. Split restarts and gaps first. The minimum window is six records and the stride must be positive. Incomplete channels are omitted with a warning. Tables appear only when their inputs and minimum lengths are available.

| Table | Reading |
|---|---|
| `signals`, `windows`, `regimes`, `resource_segments` | Full selected channel rows, moving windows, numeric phase summaries and intervals of constant walker count |
| `complexity_entropy`, `multiscale` | Windowed permutation entropy versus local LZ complexity from `firing_var`, and permutation entropy at successive coarse-graining scales |
| `psd`, `psd_curves`, `dfa` | Welch log–log fits, thinned positive power samples in cycles per endogenous tick and fluctuation exponents |
| `pca`, `pca_variance`, `recurrence` | PC1–PC3 display sample, explained fractions and recurrence on all projected rows within distance 0.5 |
| `correlation_integral` | Correlation fraction versus radius and the scalar embedding dimension proxy |
| `epci` | Retrospective LZ values at event and baseline ticks, labeled by `kind` |
| `granger_links`, `granger_density` | Pairwise lag-5 SSR F tests and fraction of 12 directed pairs below unadjusted p = 0.01 |

Granger requires `connectome_entropy`, `complexity_cycles`, `firing_var` and `vt_unique` with nonzero variance and at least 80 samples per eligible phase. Disjoint intervals bearing the same phase label suppress the Granger tables with a warning. P-values measure predictive association. EPCI additionally requires `active_synapses`, `sie_v2_reward_mean`, `sie_novelty` and `text_emissions`. Events require at least 20 emissions, separation of at least 128 ticks and a complete 256-tick forward window. Calibration uses the full selected interval. Controls use zero emissions at their start tick and the original seed 0.

The engine comes from `Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/dashboard_engine.py` in the original analysis tools, SHA-256 `0f96319bb64210d58bb0d2a4f4318b13a24e2a5439929113517594be007ba10b`. Its scientific definitions come from *Complexity Metric Dashboards for Artificial Consciousness* (February 2026). The packaged engine defers the statsmodels import and treats infeasible tests as missing. The bridge validates the selected clock and columns before applying these instruments.
