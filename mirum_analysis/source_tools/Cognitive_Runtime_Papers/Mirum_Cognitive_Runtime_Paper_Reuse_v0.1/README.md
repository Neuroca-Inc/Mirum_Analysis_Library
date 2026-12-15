# Mirum phase/metastability research reuse v0.1

Read-only analysis bundle. **This does not modify the organism, Germ, Engram, accepted runtime lineage or runtime behavior.**

Contents: `RESEARCH_REUSE_REVIEW.md` (archive audit, eight-paper crosswalk, sensorimotor experiment gates), `mirum_regime_observer.py` (complete standalone observer), `fixtures/` (exact archived primary snapshot and transition tables, source-derived binary endogenous-tick input stream), `results/` (analysis products and copies of two original archive figures), `tests/` (seven regression and negative-control tests).

Requires Python with `numpy`, `pandas`, `scikit-learn`.

```bash
python mirum_regime_observer.py \
  --snapshots fixtures/snapshot_metrics_fullrun.csv \
  --observations fixtures/input_flags_fullrun.csv.gz \
  --expected-input-sparse 1 --expected-input-dense 0 \
  --reported-transitions fixtures/phase_transition_events_fullrun.csv \
  --output results
python -m unittest discover -s tests -v
```

`--expected-input-*` is historical-reproduction-only; omit these flags in new experiments unless preregistered. The historical `t` values are rendered as `endo_tick`. The observer uses no exogenous clock for runtime causality.
