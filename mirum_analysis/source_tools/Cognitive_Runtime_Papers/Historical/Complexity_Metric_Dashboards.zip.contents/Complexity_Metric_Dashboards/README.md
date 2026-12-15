# Complexity_Metric_Dashboards_for_Artificial_Consciousness — bundle

This bundle contains:
- The compiled PDF manuscript: `Complexity_Metric_Dashboards_for_Artificial_Consciousness.pdf`
- Upstream data packages (zips): `upstream_packages/`
- Derived artifacts (tables + figures): `paper_figures/`, `tables/`
- A reproduction script: `scripts/reproduce_paper_artifacts.py`

## Quick start

From this bundle root:

```bash
python scripts/reproduce_paper_artifacts.py --upstream-dir upstream_packages --out-dir derived_artifacts
```

This regenerates:
- `derived_artifacts/figures/*.png`
- `derived_artifacts/tables/*.csv`
- `derived_artifacts/SHA256_MANIFEST.json`

## Notes
- This paper is a T2 instrument report with a T3 smoke demonstration (single run).
- The terms "consciousness" and "consciousness score" are used operationally: this bundle measures differentiation, integration, scaling, and directed coupling; it does not assert subjective experience.

## Provenance
- Commit: 91332f4cf89a52d239eaab6659b8df8d8b9f3202
- Generated: 2026-02-21
