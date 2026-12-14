# Original instrument catalog

This is a static source index for `Mirum_Analysis_Tools-20261213-185642.zip`. Use the library's native commands for routine analysis. Use the sources here when reproducing a specific historical measurement or checking how the original measured it.

**Original archive SHA-256** `626955c48723fd7f0807f874b8af8749c875fb1641d1c4d0c51fd5ba163cc395`

The source tree contains 2,300 ordinary files including 17 ZIP containers. The containers add 504 file paths. Across the 2,804 paths there are 2,397 distinct byte strings. Counts exclude directory entries. A sum of file sizes would count the nested contents twice.

## What is preserved

| Index | Contents |
|---|---|
| `mirum_analysis/resources/inventory.csv` | Every file path, byte count, digest, category, family, representative path and bundled source if available |
| `mirum_analysis/resources/tools.json` | 497 script origins with purpose, role, arguments, imports, static cautions and canonical IDs |
| `mirum_analysis/resources/sources.zip` | 539 unique payloads restoring 680 selected files, including every script, original notices, configuration, selected documentation, the complete offline cognitive dashboard and the regime observer's three fixtures |

All original code bytes are preserved, including the historical defect described below. Other run data, outputs, author exchanges and caches generally stay in the original archive. Retrieve them by exact path and digest. Keep archived sources in a separate work tree. Some launch experiments, change files, import the runtime or assume machine-specific paths. Original licenses and third-party notices travel with their files. The current library does not import the archived code.

### Source counts

The archive contains 445 ordinary Python files and 47 nested Python copies. The 492 Python origins resolve to 360 distinct Python bodies. The other original scripts are shell and JavaScript. Every nested script has an exact outer copy.

| Role | Origins | Unique representatives | Purpose |
|---|---:|---:|---|
| analysis | 160 | 88 | Analysis scripts and reusable scientific routines |
| support | 23 | 15 | Data preparation, plotting assets, packaging, provenance and helpers |
| review | 12 | 12 | Archive checks, verification and audits |
| test | 121 | 76 | Test programs and test helpers |
| runtime | 175 | 167 | Runtime code, experimental launchers and control overlays |
| fixture | 6 | 5 | Historical implementations and isolated probe inputs |
| **Total** | **497** | **363** | |

An origin represents one path. A representative is one exact SHA-256 identity, counted under its selected path's role. Selection prioritizes a direct file, the cleaned `tools` branch, cognition packages, VDM packages, then other locations. This chooses a convenient copy of identical bytes. Different revisions remain distinct. A family can contain several implementations or a script used with multiple datasets.

## Finding an original

Paths start inside `Analysis_Tools/`. A nested ZIP member is written as `archive.zip!/directory/file`. In a restored directory it becomes `archive.zip.d/directory/file`. In the inventory, `canonical_path` identifies an identical file. A nonempty `source` identifies the one ZIP member whose bytes restore that path. To rebuild sibling imports, restore each selected destination including aliases. Extracting the inner ZIP alone omits repeated paths.

Each tool has a stable slug with a path-digest suffix. `canonical` refers to another tool ID or the same ID. `arguments` and `flags` record statically detected argparse declarations. `imports` lists syntactic imports, including optional and local modules. `main_guard` indicates a detected main guard. Inspect defaults, dynamic arguments, environment and dependencies in the actual file before using it. Scripts with checked syntax can still depend on unavailable runs or external scientific libraries.

### Offline historical displays and fixtures

Open `Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/MIRUM_Dashboard.html` in the restored tree to explore the recorded 15,040 ticks. The original dashboard manifest verifies all 30 listed files. Keep the original HTML and pass a fresh `--out` when rebuilding. The 14 entries in `Mirum_Pulse_Study/analytics/instruments.csv` also match their restored source hashes.

The regime observer directory `Mirum_Cognition_Analytics/Mirum_Cognitive_Runtime_Paper_Reuse_v0.1/` includes its snapshot metrics, transition events and input-flag fixture. Use the original README's parameter choices only for the historical fixture. Leave historical expected-input labels out of new work unless the design independently specifies them.

### Corrections that affect reuse

- `tools/data_analysis/README.md` separates current state observations from historical speech and composer measures. Keep the historical `say` channel on the VDM/Aura branch. Preserve modern UTE input, reafference and motor activity in their own fields.
- The archived core tick builder drops duplicate `t` values and expands missing ticks. It calls `.fillna()` on both `ute_in_count` and `ute_text_count`. The fallback integer cannot support that method if either column is absent. Inspect the original gaps before using its table.
- The snapshot script `01_compute_snapshot_metrics.py` requires `--snap_dir`, as its parser specifies. The original README uses `--h5_dir`, which belongs to a different script.
- The F3 and F15 event-based correction reports nine territories in three recovered segments. The ranges are 9343–10489, 12441–12930 and 15537–15924. There are gaps between them. Keep the scope of any constancy claim to those intervals.
- `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/README.md` records an empty event projection in `vdm_convert.py` and a speech-schema failure in `run_all.py`. Confirm event counts against the source before interpreting the historical panels.
- The only failed Python syntax check is `vdm_data_analysis/bundles/vdm_four_proofs_fullrun_from_snapshots_v1/scripts/run_four_proofs_fullrun.py`. Preserve its original. In a separate working copy, remove the two stray backslashes on line 457 to obtain the line below. The modified bytes pass Python AST parsing. The historical dataset and numerical outputs still require a separate reproduction.

```python
    plt.xticks(range(len(epochs)), [f"{e['start']}-{e['end']}" for e in epochs], rotation=45, ha='right')
```

## Independent check of Aura O-information

The source at `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/run_consciousness_suite_aura.py` uses `gaussian_mi_matrix` on nine measured channels. Its dual total correlation calculation omits the joint term `½ ln det Σ`. With entropy constants canceled, Gaussian DTC is the joint log volume minus the sum of the single-channel conditional log standard deviations. O-information is TC minus DTC. The omitted joint term makes the result sensitive to the units of an individual signal.

I checked the original nine-channel table and its `window_TC_DTC_O.csv` using QR factorization of centered observations for joint log volume and nine separate least-squares residuals for conditional log scales. The production routine uses eigenvalues and a precision diagonal instead. Appending square-root ridge rows to the observations isolates the original term error from the choice of regularization.

| First interval, ticks 9343–9492 | O-information |
|---|---:|
| Archived value at center tick 9418 | −26.2388694034 nats |
| Archived formula after multiplying complexity by 1,000 | −19.3311141244 nats |
| Joint term restored with the original ridge | +1.4690971496 nats |
| Corrected estimate without the ridge, either unit convention | +2.6989525064 bits |

The independent implementation and library agreed on all 502 eligible windows within 4 × 10⁻¹² bits for TC, DTC and O in this run. Another 234 windows had a constant channel and 30 crossed a tick gap. Of the eligible windows, 385 had positive O after the term repair alone and 334 had positive O after removing the ridge as well. The overlapping windows describe one recording. Any conclusion based on the original all-negative series needs reanalysis, including downstream uses in `f7_infoflow_higherorder_landscape.py`. The [information-flow guide](flow.md) gives the definitions and controls.

Reproduce from the project root using the unchanged original ZIP. The audit validates the original SHA-256 and tests both independent synthetic channels and the historical data. It prints JSON on successful comparison.

```sh
python tests/independent_information.py /path/to/Mirum_Analysis_Tools-20261213-185642.zip
```

## Current-use source candidates

The `tools/` tree contains 16 scripts with both a detected main guard and declared command-line arguments. These are candidates for original-method inspection. The count measures interface availability. Supplied files, dependency versions and results need separate validation. Read the current-use README first. Use the restored root as the import root when a script imports `tools.data_analysis.common`.

| Source | Static positional and option names |
|---|---|
| `tools/data_analysis/01_ingest/00_build_tick_table_core.py` | `--events --out_csv_gz` |
| `tools/data_analysis/01_ingest/01_dashboard_metrics_core.py` | `--events --html --out` |
| `tools/data_analysis/02_snapshot_connectome/01_compute_snapshot_metrics.py` | `--snap_dir --out_csv --topk --kmin` |
| `tools/data_analysis/02_snapshot_connectome/02_h5_structural.py` | `--h5_dir --out` |
| `tools/data_analysis/02_snapshot_connectome/run_connectome_geometry_projectionmap_analysis.py` | `--run_dir --out_dir --seed --grid_size` |
| `tools/data_analysis/02_snapshot_connectome/run_node_correspondence_matching.py` | `--h5_dir --out_dir --k_spec` |
| `tools/data_analysis/03_dynamics_timeseries/02_four_proofs.py` | `--tick_table --snapshot_metrics --out_dir --hz --steady_start` |
| `tools/data_analysis/03_dynamics_timeseries/derive_h.py` | `--input --output --quiet` |
| `tools/data_analysis/03_dynamics_timeseries/f13_state_space_recurrence.py` | `--bundle-zip --csv-path --out-dir --epsilon` |
| `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/clock_alignment_nulls.py` | `input --signal --hz --out --wall-period-min --wall-period-max --tick-period-min --tick-period-max --shuffle-count --seed` |
| `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/runtime_timing_audit.py` | `repo --json --markdown` |
| `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/sie_periodicity_scan.py` | `input --signal --signal-name --hz --out-dir --min-distance --min-prominence --wall-period-min --wall-period-max --tick-period-min --tick-period-max` |
| `tools/data_analysis/03_dynamics_timeseries/verify_endogenous_clock.py` | `--input --out-dir --prefix --dt-max-s --epoch-boundaries --min-period-s --max-period-s --min-period-ticks --max-period-ticks --min-peak-distance --window-size --window-step` |
| `tools/data_analysis/06_operator_input_state/d5_1_operator_state_differentiation_no_say.py` | `--data-dir --exchange --out-dir --n-perms` |
| `tools/data_analysis/07_manifest_utilities/04_manifest_tables.py` | `--aura_dir --metric_inventory --out` |
| `tools/runtime/compare_runs.py` | `baseline_dir candidate_dir --stream --ignore-field --allow-added-field --allow-removed-field --abs-tol --max-diffs --json --no-fail` |

## Instrument families

For each family, the table gives a representative path for every distinct analysis, review or support script. Runtime, test and fixture paths are searchable in the full machine index. The ID distinguishes different versions with the same filename. `CLI` means a main guard and explicit argparse parameters were found. `Inspect` includes modules, templates and fixed-path programs.

### ingest

Normalize one run of scalar or event logs to indexed tables. Keep original event type and clock. Use the cleaned core builders for current telemetry.

| ID and purpose | Source | Entry |
|---|---|---|
| `00-build-tick-table-core-2b283b887c` · Construct the scalar tick table from event logs without an output channel. | `tools/data_analysis/01_ingest/00_build_tick_table_core.py` | CLI |
| `01-dashboard-metrics-core-34061ed351` · Extract tracked dashboard fields from scalar events and HTML definitions. | `tools/data_analysis/01_ingest/01_dashboard_metrics_core.py` | CLI |
| `common-fd04e2a2e3` · Shared parsing, dashboard and snapshot utilities for sibling scripts. | `tools/data_analysis/common.py` | Inspect |
| `00-build-tick-table-f215818fe4` · Join historical event logs and optional output-channel records by tick. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/00_build_tick_table.py` | CLI |
| `01-dashboard-metrics-11eb636d95` · Compare historical dashboard fields with telemetry and UTD observations. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/01_dashboard_metrics.py` | CLI |
| `create-aura-inputs-f51be5435a` · Reconstruct Aura time series and derived PCA inputs from raw events and UTD shards. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/create_aura_inputs.py` | Inspect |
| `create-aura-inputs-lean-b5ae6ab467` · Reconstruct Aura time series and derived PCA inputs from raw events and UTD shards. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/create_aura_inputs_lean.py` | Inspect |

### clock

Reconstruct event timing, SIE cycles and wall-clock controls. Measured wall time, nominal rates and endogenous tick order carry different evidence.

| ID and purpose | Source | Entry |
|---|---|---|
| `endogenous-clock-io-037c8923d9` · Read clocks, boundary definitions and tick rows for the clock verifier. | `tools/data_analysis/03_dynamics_timeseries/endogenous_clock_io.py` | Inspect |
| `endogenous-clock-metrics-8805d86d32` · Compute clock evidence tables from aligned rows. | `tools/data_analysis/03_dynamics_timeseries/endogenous_clock_metrics.py` | Inspect |
| `f8-tick-duration-44db830515` · Measure the endogenous tick-duration sequence. | `tools/data_analysis/03_dynamics_timeseries/f8_tick_duration.py` | Inspect |
| `clock-alignment-nulls-7590ab53c7` · Compare observed clock alignment against timing controls. | `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/clock_alignment_nulls.py` | CLI |
| `runtime-timing-audit-9544b8f2fe` · Inspect runtime source for timing touchpoints to review. | `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/runtime_timing_audit.py` | CLI |
| `sie-periodicity-scan-7b9a9e498c` · Locate SIE peaks, period and amplitude against tick or measured elapsed time. | `tools/data_analysis/03_dynamics_timeseries/vdm_periodicity_tools/scripts/sie_periodicity_scan.py` | CLI |
| `verify-endogenous-clock-fe802b8796` · Regenerate the clock evidence tables from runtime ticks. | `tools/data_analysis/03_dynamics_timeseries/verify_endogenous_clock.py` | CLI |
| `f8-temporal-microstructure-analysis-dd4744d15f` · Compare temporal microstructure across epochs. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F8_temporal_microstructure_scripts/f8_temporal_microstructure_analysis.py` | CLI |

### structure

Read a sparse snapshot, then compare compatible snapshots. Check stable node identity first. The historical Hungarian assignment builds a quadratic cost matrix.

| ID and purpose | Source | Entry |
|---|---|---|
| `compare-engrams-389e2ff4b2` · Compare detached Engram v2 snapshots by registered state family. | `Mirum_Pulse_Study/stock/compare_engrams.py` | Inspect |
| `01-compute-snapshot-metrics-44f5c234fc` · Extract degree, hub membership, territory and sparse connectivity metrics. | `tools/data_analysis/02_snapshot_connectome/01_compute_snapshot_metrics.py` | CLI |
| `02-h5-structural-3496d154cb` · Measure sparse edge turnover, distribution drift and territory masses. | `tools/data_analysis/02_snapshot_connectome/02_h5_structural.py` | CLI |
| `run-connectome-geometry-projectionmap-analysis-bc3d7b6894` · Compare connectome geometry and grid projection against reference layouts. | `tools/data_analysis/02_snapshot_connectome/run_connectome_geometry_projectionmap_analysis.py` | CLI |
| `run-node-correspondence-matching-1a2e4f887d` · Estimate correspondence between adjacent snapshots with embedding and assignment. | `tools/data_analysis/02_snapshot_connectome/run_node_correspondence_matching.py` | CLI |
| `02-h5-structural-3ec88e1ce5` · Measure sparse edge turnover, distribution drift and territory masses. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/02_h5_structural.py` | CLI |
| `run-10k-h5-snapshot-analysis-0c4ed51eba` · Reproduce structural drift tables from the 10k HDF5 snapshot series. | `vdm_data_analysis/bundles/vdm_10k_h5_snapshot_struct_validation_v1/scripts/run_10k_h5_snapshot_analysis.py` | CLI |

### tails

Compare degree distributions, Lorenz curves, Gini and fitted tails. Track minimum tail size, cutoff and fit alternatives before interpreting a trend.

| ID and purpose | Source | Entry |
|---|---|---|
| `compare-scale-free-ab-template-58bb7486bf` · Compare heavy-tail and Gini estimates across two runs. | `vdm_data_analysis/bundles/vdm_transition_comm_detector_eta_v1/scripts/compare_scale_free_ab_template.py` | CLI |
| `generate-heavytail-scale-free-gini-pack-1k-e6ee29710a` · Fit degree tails and measure inequality in the archived 1k connectome. | `vdm_data_analysis/vdm_scale_free_1k_analysis/scripts/generate_heavytail_scale_free_gini_pack_1k.py` | CLI |
| `run-scale-free-analysis-1k-11a57d3a59` · Fit degree tails and measure inequality in the archived 1k connectome. | `vdm_data_analysis/vdm_scale_free_1k_analysis/scripts/run_scale_free_analysis_1k.py` | CLI |

### territories

Link territory or community summaries to structural and behavioral windows. Use the event-derived territory series and check the F3/F15 correction notes.

| ID and purpose | Source | Entry |
|---|---|---|
| `f3-late-territory-community-phenotypes-e632c209b2` · Compare late territory masses and community phenotypes. | `tools/data_analysis/05_territory_structure/f3_late_territory_community_phenotypes.py` | Inspect |
| `d57-territory-behavior-analysis-e08bd089f9` · Align historical behavior with assigned territories. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F3_territory_maps/d57_territory_behavior_analysis.py` | Inspect |

### dynamics

Reconstruct state-space recurrence, structural regimes, scalar H and boundaries. State labels depend on their inputs and fit interval. Record alignment and derivation.

| ID and purpose | Source | Entry |
|---|---|---|
| `mirum-regime-observer-a6bb2f77a4` · Track metastable structural regimes using detached snapshots and observations. | `Mirum_Cognition_Analytics/Mirum_Cognitive_Runtime_Paper_Reuse_v0.1/mirum_regime_observer.py` | CLI |
| `derive-h-584babb5e9` · Derive H-like scalar diagnostics from tick tables. | `tools/data_analysis/03_dynamics_timeseries/derive_h.py` | CLI |
| `f13-state-space-recurrence-fc9e131965` · Build a recurrence table on a supplied PCA state space at the specified epsilon. | `tools/data_analysis/03_dynamics_timeseries/f13_state_space_recurrence.py` | CLI |
| `f7-pending-distinctions-analysis-dd48b2b000` · Reconstruct pending distinctions and phase transition summaries. | `tools/data_analysis/03_dynamics_timeseries/f7_pending_distinctions_analysis.py` | Inspect |
| `analyze-scalar-struct-from-logs-0108a5cc4b` · Estimate macrostates and sparse structural summaries over VDM log slices. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/analyze_scalar_struct_from_logs.py` | CLI |
| `derive-h-5285f73fa6` · Derive historical H values from raw VDM events. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/derive_H.py` | CLI |
| `run-all-55b9336c17` · Analyze pre-locality telemetry, gates and macro events from the historical scalar package. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/run_all.py` | CLI |
| `run-vdm-deep-transduction-regimes-pca-1k-7bb94b0177` · Analyze deep transduction, fitted regimes and PCA states in a 1k run. | `vdm_data_analysis/bundles/vdm_deep_transduction_regimes_pca_1k_pack_v2/scripts/run_vdm_deep_transduction_regimes_pca_1k.py` | CLI |
| `transition-eta-ed7b50d8fd` · Average scalar trajectories around macrostate transitions. | `vdm_data_analysis/bundles/vdm_transition_comm_detector_eta_v1/scripts/transition_eta.py` | CLI |

### criticality

Inspect event cascades, scalar spectra, structural drift and surrogate ensembles. Use the recorded null model and sampling axis. A fitted slope alone leaves criticality open.

| ID and purpose | Source | Entry |
|---|---|---|
| `iaaft-ensemble-3f9ece10e1` · Build iterative amplitude-adjusted Fourier surrogates of one chosen signal. | `Mirum_Cognition_Analytics/Mirum_Criticality_Reuse_v0_1/iaaft_ensemble.py` | CLI |
| `mirum-criticality-probe-bd0a88227b` · Compare endogenous-tick signal and actuation measures with shuffled references. | `Mirum_Cognition_Analytics/Mirum_Criticality_Reuse_v0_1/mirum_criticality_probe.py` | CLI |
| `render-baseline-df26bdfe4e` · Render observed and shuffled baseline diagnostics from an archived trace. | `Mirum_Cognition_Analytics/Mirum_Criticality_Reuse_v0_1/render_baseline.py` | CLI |
| `02-four-proofs-2cb534f91b` · Combine snapshot and tick tables for four historical complex-adaptive diagnostics. | `tools/data_analysis/03_dynamics_timeseries/02_four_proofs.py` | CLI |
| `run-four-proofs-fullrun-0446fe10ad` · Reconstruct full-run diagnostic panels from raw snapshots and scalar slices. | `vdm_data_analysis/bundles/vdm_four_proofs_fullrun_from_snapshots_v1/scripts/run_four_proofs_fullrun.py` | Syntax repair |
| `run-four-proofs-ebc5379ff0` · Produce the four historical diagnostic figures for an archived input layout. | `vdm_data_analysis/bundles/vdm_four_proofs_pack/scripts/run_four_proofs.py` | CLI |

### information

Estimate cross-channel dependence, lead times and higher-order structure. Condition on available history and compare lag-preserving controls. Directional estimates need matched clocks.

| ID and purpose | Source | Entry |
|---|---|---|
| `f7-infoflow-higherorder-landscape-d7c8d09856` · Estimate higher-order information landscape and divergence summaries. | `tools/data_analysis/04_higher_order_info/f7_infoflow_higherorder_landscape.py` | Inspect |
| `run-consciousness-suite-aura-bc3ed4b478` · Compute the historical suite including predictive information, connectivity and complexity proxies. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/run_consciousness_suite_aura.py` | Inspect |
| `run-leadtime-macro-te-7dd994778e` · Estimate macrostate-conditioned transfer entropy and episode lead times. | `vdm_data_analysis/bundles/vdm_leadtime_macrogoal_te_v1/scripts/run_leadtime_macro_te.py` | CLI |
| `run-macrostate-conditioned-analysis-92780e9862` · Analyze high-impact scalar patterns within inferred macrostates. | `vdm_data_analysis/bundles/vdm_macrostate_conditioned_highimpact_v1/scripts/run_macrostate_conditioned_analysis.py` | Inspect |

### intervention

Test operator differentiation, lexical ablation and prospective action timing. Use separate feature and outcome windows. Keep elapsed-since-event controls and arm labels.

| ID and purpose | Source | Entry |
|---|---|---|
| `ablate-input-content-7ff5440916` · Separate lexical input content from input presence and volume. | `Mirum_Cognition_Analytics/deliverable/scripts/ablate_input_content.py` | CLI |
| `analyze-phase-action-bee71542db` · Compare phase and state predictors of later motor events on contiguous ticks. | `Mirum_Cognition_Analytics/deliverable/scripts/analyze_phase_action.py` | CLI |
| `timing-201401deab` · Compare timing feature controls in the original phase-to-action predictor. | `Mirum_Pulse_Study/analytics/timing.py` | Inspect |
| `d5-1-operator-state-differentiation-no-say-7675f6d0b8` · Compare operator and corpus conditions through state alone. | `tools/data_analysis/06_operator_input_state/d5_1_operator_state_differentiation_no_say.py` | CLI |
| `d5-1-operator-differentiation-68439cb3a0` · Compare historical operator and corpus conditions using state and replies. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/d5_1_operator_differentiation.py` | CLI |

### historical-language

Inspect historical Aura exchanges, emitted text and composer traces. Requires a recorded output channel. Keep legacy text separate from current receptor or motor events.

| ID and purpose | Source | Entry |
|---|---|---|
| `03-utd-analysis-09b05de4a0` · Flatten UTD records and tabulate macro events and speech phases. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/03_utd_analysis.py` | CLI |
| `build-d14-package-analysis-0a68aef3e1` · Rebuild D1.4 neologism and synthesis analyses from archived provenance. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/D1_4_neologism_synthesis_scripts/build_d14_package_analysis.py` | Inspect |
| `build-d14-package-v6-9ff42f8ea3` · Rebuild D1.4 neologism and synthesis analyses from archived provenance. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/D1_4_neologism_synthesis_scripts/build_d14_package_v6.py` | Inspect |
| `f10-silence-withholding-analysis-6e24fa2ebd` · Measure differences between historical speech and silence windows. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F10_silence_withholding_scripts/f10_silence_withholding_analysis.py` | Inspect |
| `f11-cross-source-direct-analysis-6a10787cf0` · Compare cross-source themes and motif overlap. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F11_thematic_independence_scripts/f11_cross_source_direct_analysis.py` | CLI |
| `f11-thematic-independence-public-archive-c12e903b68` · Compare cross-source themes and motif overlap. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F11_thematic_independence_scripts/f11_thematic_independence_public_archive.py` | Inspect |
| `f14-composer-audit-analysis-b483819543` · Audit emitted text and the historical UTD composer path. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F14_composer_audit_scripts/f14_composer_audit_analysis.py` | Inspect |
| `f15-interaction-analysis-594c0d1c92` · Align exchange turns, probes and lags with optional state measurements. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F15_interaction_analysis/f15_interaction_analysis.py` | CLI |
| `f4-late-say-state-coupling-894b1f73a1` · Compare late speech windows and event-triggered state changes. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F4_late_say_scripts/f4_late_say_state_coupling.py` | CLI |
| `f5-boundary-attractor-analysis-996a8040d6` · Measure historical boundary-attractor patterns. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/F5_boundary_attractor_scripts/f5_boundary_attractor_analysis.py` | Inspect |
| `batch1-fixed-e9a2be11d1` · Recompute transcript content measures from the historical exchange. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/batch1_fixed.py` | CLI |
| `session-analysis-bundle-337b1f71c6` · Produce Aura session tables from exchange and telemetry evidence. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/session_analysis_bundle.py` | CLI |
| `utd-parse-and-composer-audit-5c660a1552` · Audit emitted text and the historical UTD composer path. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/utd_parse_and_composer_audit.py` | Inspect |
| `extract-say-texts-4af380d25c` · Extract legacy speech text and optional explanation fields. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/data/extract_say_texts.py` | CLI |
| `say-clean-view-dfb07ebf6a` · Extract legacy speech text and optional explanation fields. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/data/say_clean_view.py` | CLI |
| `utd-clean-94bd8cd00a` · Clean and deduplicate selected historical UTD channel records. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/data/utd_clean.py` | CLI |
| `utd-event-scan-dbbf0cc399` · Scan historical event records for selected macros. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/data/utd_event_scan.py` | CLI |
| `vdm-events-analyzer-5767ecb950` · Summarize historical event statistics and visualize event associations. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/data/vdm_events_analyzer.py` | CLI |
| `vdm-events-heatmaps-027993d210` · Summarize historical event statistics and visualize event associations. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/data/vdm_events_heatmaps.py` | CLI |
| `comm-window-detector-b6ef2b7ef2` · Derive candidate historical communication windows from scalar thresholds. | `vdm_data_analysis/bundles/vdm_transition_comm_detector_eta_v1/scripts/comm_window_detector.py` | CLI |

### dashboard

Generate or inspect research dashboards, historical panels and figures. Use matched mappings and inspect missing channels. The Aura README documents event-schema mismatches.

| ID and purpose | Source | Entry |
|---|---|---|
| `plotly-min-cff76c949e` · Bundled Plotly visualization library. See the original notices. | `Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/assets/plotly.min.js` | Inspect |
| `dashboard-engine-147d8cc7cc` · Read archived scalar telemetry and compute cognitive dashboard measures. | `Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/dashboard_engine.py` | Inspect |
| `original-reproduction-bead48b01a` · Regenerate original complexity metric panels from the upstream tables. | `Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/research/original_reproduction.py` | CLI |
| `run-dashboard-22f2fca96d` · Build or serve an observation dashboard with optional aligned comparison. | `Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/run_dashboard.py` | CLI |
| `make-publication-figures-e2b189a97d` · Render publication panels from existing Aura tables. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/make_publication_figures.py` | Inspect |
| `run-all-2aa875c005` · Run the historical Aura analysis and plotting sequence. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/run_all.sh` | Inspect |
| `vdm-analysis-dashboard-9c2efa4d2c` · Serve the legacy interactive VDM dashboard. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/vdm_analysis_dashboard.py` | CLI |
| `vdm-convert-70fe755575` · Convert an HDF5 state and optional legacy event records to dashboard JSON. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/vdm_convert.py` | CLI |
| `vdm-report-6f08927eb2` · Render a state report from a legacy snapshot and optional event observations. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/vdm_report.py` | CLI |

### archive-audit

Inspect the original historical paper bundles or preregistration assumptions. The original package is needed for each audit. Preserve the publication and run cutoff.

| ID and purpose | Source | Entry |
|---|---|---|
| `audit-causal-package-2b278d2e28` · Verify causal density and Markov entropy package evidence. | `Mirum_Cognition_Analytics/Mirum_Causal_Research_Bridge_v0.1/audit_causal_package.py` | CLI |
| `mirum-isb-recover-9ba92ea29b` · Recover integration and segregation balance inputs and compare archived outputs. | `Mirum_Cognition_Analytics/Mirum_Cognitive_Instruments_Reuse_2026-10-08/mirum_isb_recover.py` | CLI |
| `audit-four-proofs-c7db15aa1d` · Audit the four complex-adaptive signature archive. | `Mirum_Cognition_Analytics/Mirum_Four_Proofs_Transfer_v0.1/audit_four_proofs.py` | CLI |
| `analyze-gate-24de290787` · Reconstruct the predictive feature gate audit. | `Mirum_Cognition_Analytics/Mirum_PFA_P07_Reuse_Audit_20261008/analyze_gate.py` | CLI |

### pulse

Read arm trajectories, pulse histories and checkpoints. Match germ, update horizon and arm. Repeat runs from a shared seed serve as repeatability checks.

| ID and purpose | Source | Entry |
|---|---|---|
| `collect-bb87aa5f6c` · Collect Mirum instrument measurements and output tables by run. | `Mirum_Pulse_Study/analytics/collect.py` | CLI |
| `replay-aaa452b041` · Replay archived instruments over recorded Nexus telemetry and v2 engrams. | `Mirum_Pulse_Study/analytics/replay.py` | CLI |
| `compare-causal-691c07cec1` · Compare eight checkpoint branches with their two parent trajectories. | `Mirum_Pulse_Study/compare_causal.py` | Inspect |
| `measurement-f630ab2de5` · Trace movement through the sensor route to actual receptor receipts. | `Mirum_Pulse_Study/measurement.py` | Inspect |
| `replay-cells-6cb69f100b` · Reconstruct local cell histories from recorded activity, arrivals and scores. | `Mirum_Pulse_Study/replay_cells.py` | Inspect |
| `increments-e5612232fa` · Attribute integration and threshold increments under measured drive. | `Mirum_Pulse_Study/responsivity/increments.py` | CLI |
| `readout-ef5f4d6db2` · Measure pulse responsivity from detached engrams and arm contrasts. | `Mirum_Pulse_Study/responsivity/readout.py` | CLI |
| `review-trajectories-cb785a5226` · Compare measured trajectories and their ordered causal records. | `Mirum_Pulse_Study/review_trajectories.py` | Inspect |
| `summarize-58c3c7282c` · Compare three historical stock probe arms. | `Mirum_Pulse_Study/stock/summarize.py` | Inspect |

### walker

Trace scout announcements, order effects and spike feedback on archived adjacency. The probes exercise historical components. Label frozen-graph controls separately from full runtime results.

| ID and purpose | Source | Entry |
|---|---|---|
| `bus-trace-c0677e46e7` · Trace the v0.3 announcement path against frozen adjacency. | `Mirum_Walker_Bus_20261213/bus_trace.py` | Inspect |
| `presentation-529ec401ab` · Locate node presentation-order bias in a detached probe. | `Mirum_Walker_Bus_20261213/presentation.py` | Inspect |
| `spike-feedback-d6c174dd05` · Isolate scout-induced spikes on frozen graphs. | `Mirum_Walker_Bus_20261213/spike_feedback.py` | CLI |

### provenance

Index files, validate archives and compare matched runs. Provide fresh destinations. Some historical utilities replace their manifests in place.

| ID and purpose | Source | Entry |
|---|---|---|
| `verify-b5959f7dd5` · Check instrument hashes and dashboard agreement. | `Mirum_Pulse_Study/analytics/verify.py` | Inspect |
| `check-release-964817deaf` · Verify historical study release files against stored checksums. | `Mirum_Pulse_Study/check_release.py` | Inspect |
| `check-docs-front-matter-8224b6d1c7` · Check documentation metadata against the original repository rules. | `Mirum_Pulse_Study/mirum/vdm_rt/docs/governance/tools/check_docs_front_matter.py` | Inspect |
| `verify-restart-23028c4409` · Compare restored and continuous trajectory evidence. | `Mirum_Pulse_Study/mirum/verify_restart.py` | Inspect |
| `verify-617595666f` · Reconstruct probe parameters against recorded spike rasters. | `Mirum_Pulse_Study/probe/verify.py` | Inspect |
| `verify-stock-ae8c84fa2f` · Validate compact stock results. | `Mirum_Pulse_Study/stock/verify_stock.py` | Inspect |
| `verify-raw-24e1fa54cc` · Cross-check the lossless raw archive. | `Mirum_Pulse_Study/verify_raw.py` | Inspect |
| `04-manifest-tables-dbc8672a94` · Summarize artifact coverage and historical metric inventories. | `tools/data_analysis/07_manifest_utilities/04_manifest_tables.py` | CLI |
| `compare-runs-5abb167cd5` · Compare paired run event streams and configured parity exceptions. | `tools/runtime/compare_runs.py` | CLI |
| `04-manifest-tables-d3a3bd1f4e` · Summarize artifact coverage and historical metric inventories. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/04_manifest_tables.py` | CLI |
| `generate-manifest-b4b48424a5` · Build an archive manifest from designated source roots. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/provenance/generate_manifest.py` | CLI |
| `generate-salted-hash-1353b7f43c` · Generate salted file hashes for recorded provenance. | `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/tools/provenance/generate_salted_hash.py` | CLI |
| `build-provenance-index-8626cdf7f6` · Reindex the historical VDM evidence hierarchy. | `vdm_data_analysis/build_provenance_index.py` | CLI |

### experiments

Inspect pulse controls, experimental overlays and isolated assays. These scripts may launch a runtime or change state. Inspect offline as historical sources.

| ID and purpose | Source | Entry |
|---|---|---|
| `contact-d4156b6c22` · Replay movement releases against the archived sphere. | `Mirum_Pulse_Study/actuation/contact.py` | Inspect |
| `assay-6136688664` · Isolate intrinsic plasticity probes. | `Mirum_Pulse_Study/probe/assay.py` | Inspect |
| `diagnose-bffe7484c3` · Compare pulse response timing under controlled drive. | `Mirum_Pulse_Study/probe/diagnose.py` | CLI |
| `version-9aee9aa2f3` · Materialize a selected historical runtime overlay. | `Mirum_Pulse_Study/version.py` | CLI |

### runtime

Inspect archived runtime definitions, components and configuration. These sources identify the measured object. They have no role in the native analysis import path.

### tests

Inspect original runtime guards and evidence regression tests. These tests belong to their historical repository and dependencies. Run the new library tests separately.

### support

Read configuration, utility definitions and reference material. Use the original directory layout for sibling imports.

| ID and purpose | Source | Entry |
|---|---|---|
| `init-091dfbcc3c` · Package initializer for archived utilities. | `tools/__init__.py` | Inspect |
| `init-93e7e10693` · Package initializer for archived utilities. | `tools/runtime/__init__.py` | Inspect |
