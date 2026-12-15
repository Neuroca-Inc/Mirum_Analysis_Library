# Consciousness Analysis Package

This package was generated from `unified_tick_table.csv` (15040 ticks) and selected artifacts from `vdm_all_artifacts_bundle.zip`.

## Contents

### data/
- `timeseries_core.csv`  
  Full tick-level traces (raw column names) + derived deltas (e.g. `d_entropy`, `d_vt_unique`) and ratios.
- `timeseries_core_renamed.csv`  
  Same as above with friendlier column names.
- `regime_segments.csv`  
  Contiguous segments where `phase` (regime) is constant; includes start/end tick and summary deltas.
- `regime_transition_events.csv`  
  One row per regime boundary with pre/post metrics and deltas.
- `pca_state_space.csv`  
  PCA projection (PC1–PC3) of standardized [entropy, complexity_cycles, firing_var].
- `recurrence_vs_lag.csv`  
  Recurrence rate as a function of lag (computed without an NxN matrix).
- `hysteresis_scatter_data.csv`  
  Tick-level entropy/firing/complexity with entropy-direction labels for hysteresis probing.
- `hysteresis_binned_firing_var.csv`  
  Binned hysteresis curve: mean firing variance for entropy↑ vs entropy↓.
- `coupling_features.csv`  
  Feature table combining internal dynamics + behavior/navigation + text emissions.
- `coupling_correlations_pearson.csv`, `coupling_correlations_spearman.csv`  
  Correlation matrices across coupling features.
- `lag_correlations_selected_pairs.csv`, `lag_correlation_summary.csv`  
  Lag correlations for selected internal↔behavior pairings.

### figures/
Key plots for interpretation:
- Time series: `entropy_timeseries.png`, `complexity_timeseries.png`, `firing_var_timeseries.png`, `reward_novelty_timeseries.png`
- Regimes: `regime_timeline.png`, `regime_durations.png`, `transition_vectors_entropy_firing.png`
- State space: `state_space_3d.png`, `pca_attractor.png`
- Complexity diagnostics: `complexity_entropy_plane.png`
- Recurrence: `recurrence_plot_downsampled.png`, `recurrence_vs_lag.png`
- Hysteresis: `hysteresis_entropy_firing_scatter.png`, `hysteresis_binned_difference.png`
- Coupling: `coupling_correlation_heatmap.png`, plus `lagcorr_*.png`

### animation/
Single-file interactive animations that preserve **all 15040 ticks** (no downsampling):
- `pca_state_trajectory_interactive.html` (2D PCA)
- `state_space_3d_interactive.html` (3D standardized state)

Open these `.html` files in a browser and use Play/Pause + the slider to scrub the entire run.

### meta/
- `pca_meta.json` (PCA variance ratios + scaler parameters)
- `original_artifacts/` (selected original CSVs + manifest from the provided bundle)

## Notes on the “full GIF” request

A true full-frame GIF for 15040 ticks is typically very large (often hundreds of MB to multiple GB) and also requires rendering/encoding all frames.
In this runtime environment, long-running frame-by-frame encodes frequently trigger connection resets and hard time limits.

To preserve **every tick** while still delivering a single file, the package includes browser-native interactive HTML animations instead.


### Additional spectral diagnostics
- `data/psd_slopes_welch.csv` — Welch PSD log–log slope fits for key signals.
- `figures/psd_*.png` — PSD plots + fitted slope line.
