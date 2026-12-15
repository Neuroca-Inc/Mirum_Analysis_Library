# Mirum criticality research reuse companion v0.1

Read-only analysis bridge from Lietz's **Emergent Criticality and Avalanche Scaling in Non-Trained Cognitive Firing Patterns** package into the Mirum sensorimotor/retained-learning research program.

**Contents:**

- `RESEARCH_REVIEW.md`: source audit, reproduced measurements, matched-spectrum findings and eight-paper instrumentation reuse map.
- `PREREG_DRAFT.md`: a proposed native action-contingency and persistence test; awaiting approval.
- `mirum_criticality_probe.py`: CLI for one explicitly selected contiguous endogenous telemetry trace. Outputs a JSON readout with original, shuffled, block-shuffled and IAAFT matched-spectrum controls; optional event-aligned circular-shift readout.
- `iaaft_ensemble.py`: a repeated matched-spectrum null, including Fourier fidelity checks and the historical quantile sensitivity sweep.
- `render_baseline.py`: reproducible two-figure control visualization.
- `tests/test_probe.py`: unit tests for burst detection, gap refusal, IAAFT marginal preservation and optional event alignment.
- `baseline/`: exploratory results from the original archived historical data, not from October Mirum.

## Requirements

Python 3.10+; `numpy`, `pandas`, `scipy`, `matplotlib` (matplotlib used only for plots). No network requests or runtime hooks.

## Historical replay

After extracting your original `Emergent_Criticality_Lietz(1).zip`, from its `Emergent_Criticality_Lietz` directory:

```bash
python /path/to/mirum_criticality_probe.py \
  --input tables/tick_table_full.csv.gz \
  --signal-column firing_var \
  --endo-tick-column t \
  --start-endo-tick 8264 \
  --end-endo-tick 16504 \
  --event-column did_say \
  --output-json criticality_mid.json

python /path/to/iaaft_ensemble.py \
  --input tables/tick_table_full.csv.gz \
  --signal-column firing_var \
  --endo-tick-column t \
  --start-endo-tick 8264 \
  --end-endo-tick 16504 \
  --null-count 64 \
  --output-json iaaft_ensemble_mid.json

python /path/to/render_baseline.py \
  --input tables/tick_table_full.csv.gz \
  --output-dir plots \
  --signal-column firing_var \
  --endo-tick-column t \
  --start-endo-tick 8264 \
  --end-endo-tick 16504
```

The historical `t` column is explicitly **adapted** as `endo_tick`. The source's nominal 10 updates per exogenous second correspond to the 0.005–0.15 **cycles per endogenous tick** fit band used for the source's 0.05–1.5 Hz surrogate comparison. Exogenous clock readings never enter the organism as control signals here.

## Current Mirum

Pass a **single explicitly identified read-only CSV trace** with actual known column names and a complete segment to `mirum_criticality_probe.py`. `--event-column` must point to an authentic binary motor event indicator, **not** a say-event alias. For nested JSONL/other schema, inspect the source handler and write a nonmutating adapter before invoking. Do not scan or concatenate arbitrary runs.

The outputs are *diagnostic artifacts only*. They are not a component of the organism's engram or germ and cannot establish retention or native action learning on their own.

## Tests

```bash
python -m unittest discover -v -s tests
```
