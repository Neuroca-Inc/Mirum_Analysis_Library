# Mirum Phase-to-Action Research Reuse Kit (v0.1)

Contains a retrospective examination of the uploaded `Dynamic_Signal_Phase_Analysis_Lietz(1).zip` and two **read-only** executable replays. The original archive and organism are not modified. This package intentionally excludes the ~57 MB source ZIP and the old ~41 MB raw events ZIP; use the originals you already have.

## Contents

- `RESEARCH_REUSE_REPORT.md` - complete archival findings, source reconciliation, and cross-paper transfer map.
- `SMA01_PREREG_PROPOSAL.md` - unapproved prospective native action-contingency and retention experiment.
- `scripts/analyze_phase_action.py` - action-aligned PCA profiles, regime/input matched randomization, and chronological actuation forecast tests.
- `scripts/ablate_input_content.py` - separates content embedding and stimulus-count contributions to next-update PC prediction using historical raw UTD records.
- `replay_results/` - generated audit, event-profile tables, matching nulls, heldout action models, and input ablations.
- `SHA256SUMS.txt` - checksum ledger for the delivered contents.

## Reproduce from the supplied source ZIP

```bash
unzip 'Dynamic_Signal_Phase_Analysis_Lietz(1).zip'
unzip 'Dynamic_Signal_Phase_Analysis_Lietz/rum_vdm_deep_transduction_regimes_pca_1k_pack_v2.zip' -d historical_analysis

python scripts/analyze_phase_action.py \
  --tick-csv 'historical_analysis/rum_vdm_deep_transduction_regimes_pca_1k_pack_v2/results/tick_level_PCs_and_signals.csv' \
  --outdir phase_replay

python scripts/ablate_input_content.py \
  --tick-csv 'historical_analysis/rum_vdm_deep_transduction_regimes_pca_1k_pack_v2/results/tick_level_PCs_and_signals.csv' \
  --events-zip 'Dynamic_Signal_Phase_Analysis_Lietz/original_1kN_20250811_234347/1000_neurons_events.zip' \
  --outdir input_replay
```

Dependencies: Python 3.10+, `numpy`, `pandas`, `scikit-learn`. The scripts run offline with no network and do not load the modern runtime.

The numerical readouts are **exploratory and archival**. Shuffles test within-run associations, not new independent-organism replication; in the input-content test only two heldout input-message ticks exist.
