# Mirum P07 archival package reanalysis

A read-only, independently reproducible reanalysis of `Predictive_Feature_Architectures_Lietz(1).zip`.

**Begin with:** `MIRUM_PFA_REUSE_REVIEW.md`

The primary discovery is a measurement distinction: extremely high **same-tick** gate discrimination does not imply high-precision *prospective* preparation. The historical seven-feature model reproduces exactly, but average precision drops from 0.85998 at the say-event tick to 0.01492 one update tick ahead and near event prevalence two updates ahead. The work preserves the old experiment and identifies native action-selection and reafference as the next measurements.

Contents:

- `MIRUM_PFA_REUSE_REVIEW.md`: source inventory, results, interpretation, cross-paper use map and provenance audit.
- `analyze_gate.py`: full read-only analysis from the original ZIP (numpy, pandas, scikit-learn).
- `results/`: exact numeric audit, tables and no-IO figures omitted intentionally.
- `CAIRN_PREREG_DRAFT.md`: proposed, not-approved new native-learning test. No experiments executed.

Usage:

```bash
python analyze_gate.py --archive /path/to/original.zip --out ./results
```

Runtime, Germ and Engram are never touched. No historical raw datasets were altered. The original 9 MB source ZIP is not duplicated in this small deliverable.
