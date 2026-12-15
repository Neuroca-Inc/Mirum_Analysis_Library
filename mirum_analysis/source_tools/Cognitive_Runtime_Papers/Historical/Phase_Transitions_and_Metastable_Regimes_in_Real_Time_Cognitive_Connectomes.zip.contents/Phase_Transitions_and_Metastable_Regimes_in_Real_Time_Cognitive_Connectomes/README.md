# Phase Transitions and Metastable Regimes in Real Time Cognitive Connectomes

This bundle contains:
- A light set of CSV artifacts used by the paper (`tables/`)
- A reproduction script (`scripts/reproduce_phase_transitions.py`)
- Provenance: upstream data-pack zips (stored in the final *_bundle.zip under `upstream/`)

## What this paper is about
We operationalize *phase transitions* in a cognitive connectome as *abrupt switches* between
two long-lived structural regimes in a low-dimensional order-parameter plane:
- **nnz**: number of active directed edges (connectome density)
- **gini(out-degree)**: inequality / hub-dominance of outgoing degree

A proxy ``free-energy'' landscape is computed as `F = -log p(nnz, gini)` (up to an additive constant),
so long-lived regimes appear as basins/wells.

## Reproduce the derived figures
From the bundle root (after unzip):

```bash
python scripts/reproduce_phase_transitions.py --tables tables --figures reproduced_figures --tables_out reproduced_tables
```

Outputs:
- `reproduced_figures/fig3_dwell_duration_hist_fullrun.png`
- `reproduced_figures/fig4_te_top_edges.png`
- `reproduced_figures/fig5_free_energy_landscape_blood_meridian.png`
- `reproduced_figures/fig6_crossrun_order_parameter_plane.png`

## Notes
- The paper also includes two pre-rendered figures (Fig. 1–2) extracted from the upstream four-proofs analysis pack,
  because those plots were produced with the original pipeline and match earlier published drafts.
  The reproduction script focuses on the additional derived figures introduced in this paper revision.
