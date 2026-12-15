# Causal Density Dynamics and Markov Entropy in Artificial Cognition

This bundle contains:

- The paper PDF: `Causal_Density_Dynamics_and_Markov_Entropy_in_Artificial_Cognition.pdf`
- Upstream input packages under `upstream_packages/`
- Derived artifacts (figures + summary tables) under `paper_figures/` and `tables/`
- A deterministic reproduction script under `scripts/`

## What this paper is about

We quantify two different kinds of *structure* in a non-trained cognitive runtime:

1. **Directed predictability** among a small set of scalar observables, using a fast Granger-style test and summarizing it as **causal density** (fraction of significant directed edges).
2. **Coarse state dynamics**, by treating macrostate labels as a Markov chain and measuring **stationary entropy** and **entropy rate**.

The core question is whether these measurements shift across entropy-defined epochs (E1 baseline → E2 plateau → E3 baseline).

## Reproduce the paper figures and derived tables

From the bundle root (after unzip):

```bash
python scripts/reproduce_paper_artifacts.py \
  --crossdomain_zip vdm_crossdomain_patterns_analysis.zip \
  --figures_out reproduced_figures \
  --tables_out reproduced_tables
```

## Integrity

`PROVENANCE_manifest.json` contains SHA256 hashes for all files in the bundle root tree.
