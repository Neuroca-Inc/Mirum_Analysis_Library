# Emergent_Criticality_and_Avalanche_Scaling_in_Non-Trained_Cognitive_Firing_Patterns (paper + reproducibility bundle)

This bundle contains:
- The compiled PDF paper
- A self-contained arXiv-style LaTeX source package
- All upstream analysis packages used as inputs
- All derived tables/figures referenced by the manuscript
- A deterministic reproduction script and SHA256 hashes

## Files
- `Emergent_Criticality_and_Avalanche_Scaling_in_Non-Trained_Cognitive_Firing_Patterns.pdf` : compiled manuscript
- `vdm*.zip packages` : original data/analysis packs used as inputs
- `tables/` : regenerated tables and figures
- `paper_figures/` : the subset of figures referenced in the manuscript
- `scripts/reproduce_paper_artifacts.py` : one-command artifact reproduction
- `PROVENANCE_manifest.json` : integrity hashes for all bundle files

## Reproduce derived artifacts
From the bundle root:

```bash
python scripts/reproduce_paper_artifacts.py \
  --upstream-dir upstream_packages \
  --out-dir derived_artifacts
```

## Provenance
- Commit: 91332f4cf89a52d239eaab6659b8df8d8b9f3202
- Generated: 2026-02-21
