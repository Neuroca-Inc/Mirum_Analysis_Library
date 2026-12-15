# Integration–Segregation Balance in Zero-Training Cognitive Regimes (Bundle)

This bundle contains the paper PDF, upstream data packages, and deterministic scripts to reproduce all derived tables/figures used in the paper.

## Contents

- `Integration_Segregation_Balance_in_Zero-Training_Cognitive_Regimes.pdf`  
  Final compiled PDF.

- `Paper artifacts`
  - `tables/` (window metrics + tick tables)
  - `consciousness_package.zip` (tick-level core timeseries; used for entropy-window means)
  - `vdm_regime_decision_resultsets.zip` (auxiliary; not required by the main script)

- `paper_figures/`  
  Convenience mirror of figure PNGs used in LaTeX.

- `scripts/reproduce_paper_artifacts.py`  
  Deterministic reproduction script.

- `PROVENANCE_manifest.json`  
  Hashes for all files in the bundle.

## Reproduce

From the bundle root:

```bash
python scripts/reproduce_paper_artifacts.py --upstream-dir upstream_packages --out-dir derived_artifacts
```

- `derived_artifacts/`  
  Regenerated outputs used by the paper:
  - `derived_artifacts/figures/*.png`
  - `derived_artifacts/tables/*.csv`

## Notes

- Information quantities are reported in **nats**.
- The script assumes 500-tick windows centered at `tick_center` (±250) for computing window-mean connectome entropy. This matches the standard construction used in the provided windowed metric tables.
