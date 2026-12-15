# Mirum: Reuse Review of Dynamic Signal Phase Analysis

**Date:** 2026-10-08  
**Scope:** Original archived 1k-node VDM cognitive runtime; read-only analysis and instrumentation transfer.  
**Status:** Retrospective results reanalyzed; current Mirum runtime not changed; proposed live sensorimotor experiment remains unapproved.

## 1. Source inventory

The supplied `Dynamic_Signal_Phase_Analysis_Lietz(1).zip` contains the published phase-space paper and LaTeX, `KEY_RESULTS.md`, `README.md`, an archived 1k run, a source event archive (`1000_neurons_events.zip`), a `status_1k_with_say_and_regime.csv`, five late HDF5 sparse-structure snapshots, reasoning-analysis data, and a nested 1k PCA analysis pack with 26 result tables, figures, the analysis script, and provenance metadata.

The nested pack is named `rum_vdm_deep_transduction_regimes_pca_1k_pack_v2.zip` in the supplied outer archive. This is the literal archive name; the documentation calls it `vdm_deep_transduction_regimes_pca_1k_pack_v2.zip`. Do not silently rename this in provenance.

### Bound source hashes (SHA-256)

| Source | SHA-256 |
| --- | --- |
| Outer submitted ZIP | `6f843afa6a2de011f4c3b5ec12ccb8f0a4107cbe4655eaf8099633bfa5c36e6` |
| Nested historical event ZIP | `775bf8ae8ecdb6c04d87ae6fbb0588664244e4c772eb647e06a162d0028e1704` |
| Historical `results/tick_level_PCs_and_signals.csv` | `899d93e2303a6e9784f995181384bd6de36590f020856cbeb7b51d77a87ba3dd` |
| Historical reproduction script (packaged bytes) | `27c0f4574f137c0a725d77110fe4c3f62fc6abe1ddc3e1fde9899c4ad65f1b67` |

### Provenance checks

- Of the nested `SHA256_INDEX.csv`'s 45 entries, **41 verify**, **three differ** (`README.md`, the index's self-hash, and the historical reproduction script), and **one is absent** (`provenance/run_metadata.json`). The self-hash is not an independent integrity check.
- The separate `PROVENANCE_manifest.json` contains the **actual** historical script hash. The older hash ledger is inconsistent with the bundled script; this does not imply the script was maliciously changed.
- The historical script's output contract is not the same as the 26 delivered result filenames; it cannot be assumed to regenerate the full packaged analysis as-is. Preserve the existing results as immutable observations and establish a separate, validated analysis-lineage manifest before paper-level reissuance.
- The main PCA data table itself **matches** the old SHA ledger. The analyses below consume that exact table.

## 2. Historical run boundaries

- Archived raw stream: 78,343 tick telemetry rows, from endogenous update 316741 through 394873; broader source summary includes 332 say events.
- Published PCA overlap: **16,746 usable tick rows**, 359521 through 385094, with **91** say markers. The old paper reports eight PCs accounting for **89.18%** of feature variance; the bundled EVR table independently sums to **0.8917577** over PCs 1-8.
- The PCA table contains **252 discontinuities**, with **8,828 unobserved updates** within its numeric extent (largest gap: 87 missing updates). A consecutive row is not necessarily a consecutive `endo_tick`.
- Raw status annotations change regime label **4,535 times** across these 16,746 rows. Regime 1 has only **23** observations. Consequently, the externally annotated labels must not be equated automatically with long-lived organism macrostates.
- The 30-microstate transition table reports leading nonstationary eigenvalue `0.9978039` and implied timescale approximately **454.85 observed transition steps**. This is a property of the coarse Markov estimator, not a verified residence time in exogenous seconds. Legacy cross-gap adjacency may influence it.

## 3. NEW: action-locked state signature from the archive

A new replay treats `did_say` only as a historical motor-actuation timestamp. It excludes noncontiguous update pairs and compares action-tick PC values with unrelated background ticks matched on the recorded regime and input-present status. Background control ticks within 10 endogenous updates of any action are excluded. Each reported null mean is estimated using 2,000 random draws (seed 20261008).

| PC / relative action update | Action mean | Matched-control mean | Action minus control | Empirical two-sided p |
| --- | ---: | ---: | ---: | ---: |
| PC3, -1 | -4.1335 | -0.8456 | -3.2879 | 0.0005 |
| PC3, 0 | +6.0803 | +0.4050 | +5.6753 | 0.0005 |
| PC3, +1 | -2.1081 | +0.0191 | -2.1272 | 0.0005 |
| PC1, -1 (secondary channel) | +1.3193 | +0.5980 | +0.7212 | 0.0005 |

The **pre-release suppression → release pulse → post-release excursion** is present in this historical analysis space. PC3's top positive loadings include `b1_delta`, `b1_value`, `complexity_cycles`, and `b1_z`, so the result is expected to be sensitive to the previously instrumented actuation gate. It is an **actuation-boundary phenotype**, not a proof of autonomous goal formation, learned control, or subjective experience. The regime and input-matched randomization does not preserve all temporal dependencies; the p-values are within-run screening evidence.

### Chronological heldout predictions from preceding endogenous update

The instrument predicts whether a historical say-event occurs at `endo_tick + 1` from PCs recorded at `endo_tick`. Training uses the first 70% of valid contiguous pairs; final 30% is held out (4,948 examples, 32 say events). The fitted classifier is an **offline scientific readout only** and does not change the organism.

| Readout | ROC AUC | Average precision |
| --- | ---: | ---: |
| Eight PCs | 0.9341 | 0.2195 |
| PC3 only | 0.9221 | 0.1674 |
| Seven PCs excluding PC3 | 0.6943 | 0.0165 |
| Test-set event prevalence | — | 0.00647 |

For horizon +5, identical modeling does not generalize (`AUC=0.3871`, `AP=0.00523` using eight PCs). This asymmetry is useful for establishing a **short-term action-gate measurement horizon**, but it does not establish the absence of longer-horizon cognitive predictions, because a different temporal model could behave differently.

## 4. NEW: lexical content vs input occurrence / magnitude

The paper's `KEY_RESULTS.md` reports a mean next-PC predictive `R²` gain of approximately **+0.1340** from augmenting internal PCs with **both** input content embeddings **and** input-count channels. The per-PC published table attributes a `+0.7253` improvement to PC5, where prediction remained negative (`R²=-0.8751` baseline to `-0.1498` augmented). Thus the mean gain is not uniformly distributed across internal features.

A separate read-only replay (contiguous updates, chronological split, SVD fit only on nonempty *training* messages) isolates contributions:

| Input feature treatment | Mean heldout R² across PC1-PC6 |
| --- | ---: |
| Internal PCs only | 0.3234 |
| + input message/count channels | 0.4479 |
| + lexical embeddings only | 0.3473 |
| + both counts and lexical embeddings | 0.4593 |
| + counts and shuffled lexical embeddings | 0.4603 mean of 25 shuffles |

**Coverage restriction:** 2,383 nonempty-input ticks occur in the training portion, but **only two** occur in the heldout test portion. This replay establishes that count-bearing channels explain most apparent prediction improvement in this heldout partition. It **cannot** decide whether input semantics are functionally represented when messages actually arrive, because almost no heldout messages are present. Shuffled lexemes cannot be treated as a definitive content-null test under this coverage. Dedicated, balanced-input experiments are required.

This is a design constraint for the modern experiments: explicitly stratify by input presence, input amount, content identity, and observation phase before interpreting any information-transfer gain.

## 5. Reusable instrumentation across the earlier runtime papers

| Historical source | Transfer into current Mirum experiments | Avoid importing as-is |
| --- | --- | --- |
| Dynamic Phase-Space / PCA | Internal state trajectories, effective dimensionality, event-locked action projection, slow-mode spectrum | Old PC basis, raw regime labels, and missing-tick transition semantics |
| Predictive Feature Architectures for Say Events | Separate motor-gate timing from action identity and downstream content; prospective state-to-actuation readout | Old `b1_z` threshold and near-perfect same-update decoder statistics as evidence of learned action |
| Phase Transitions and Metastability | Structural `nnz`/degree-Gini basins, dwell and escape measurements, input-conditioned transitions | Directly transplanting old basin centers to a changed sparse connectome |
| Causal Density / Markov Entropy | Directed predictability, transition entropy, effective occupancy, conditional modeling | Interpreting Granger or lag-0 transfer entropy as randomized causal intervention |
| Integration–Segregation / O-information | Monitor joint dependency and output-channel isolation, MIP singleton and effective integration | Treating numerical O-signatures as architecture-invariant or evidence of experience |
| Emergent Criticality / Avalanche Scaling | Excitability, burst durations, spectral bands, temporally shuffled surrogates | Optimizing for an exponent rather than measured behavioral improvement |
| Complexity Dashboards | Sparse, bounded-window multi-measure read-only sidecar diagnostics | A single consciousness scalar, full-history global scans, engram contamination |
| Four Complex-Adaptive Signatures | Hub-set recurrence, two-basin structural occupancy, and ADC Hellinger speed | Treating network plasticity as monotonic state growth |
| Aura Distinction Inventory | Event-locked contraction/release/rebound, operator-input discrimination, structural reorganization without growth | Pooling Aura's 5k organism numbers with archived 1k runs without metric and lineage alignment |

### Metric compatibility warning

The February **Four Complex-Adaptive Signatures** paper lists structural clusters with mean degrees `14.88 / 21.04` and Gini `0.907 / 0.769`; **Phase Transitions and Metastable Regimes** lists almost exactly corresponding active-edge centers `14877.96 / 21035.56` for a 1k graph, but Gini `0.5403 / 0.4404`. Both present these as out-degree inequality. Before consolidating their numeric baselines, compare source definitions and extraction code. This is an unresolved **metric alignment** question, not a reason to discard the qualitative two-basin finding.

Likewise, the predominantly positive O-information reported for an older 15,040-tick trace and the persistently negative O-information reported in the later 5k Aura inventory must remain separately scoped until channel sets, normalization, and estimator implementations are reconciled.

## 6. How the readout should attach to modern sensorimotor work

The observer belongs **outside** the cognitive state and outside the engram. The observer may consume bounded event windows and retained, minimally sufficient observation data, but it must never mutate the organism to improve a diagnostic score. Exogenous timing is provenance, not an invented endogenous controller.

**Proposed read-only event fields** (map to actual runtime APIs only after current-source inspection):

- `germ_hash`, `runtime_source_hash`, `endo_tick`, `exo_timestamp_utc` (observation provenance), `exo_time_s` / `exo_dt_s` (telemetry if useful).
- Afferent: `sensor_frame_id`, `port_id`, `stimulus_identity`, `stimulus_amount`, `ingress_endo_tick`.
- Internal observation: scalar state feature vector plus bounded sparse local changes and scout-role provenance. Current walkers belong to `ScoutPopulation`, with **nine persistent specializations** and `scouts.walkers` as the total, and `scouts.hops` as traversal depth. Historical `vt_walkers` cannot be identified directly with current specialized walker semantics.
- Efferent: `action_id`, `action_identity`, `selection_endo_tick`, `emission_endo_tick`, `emission_port`, `actuation_result`.
- World effect / reafference: `contingency_id`, `world_transition_id`, `reafferent_frame_id`, `reafferent_endo_tick`, and an explicit link to the action actually responsible.
- Persistence probe: check independent whole-organism engram continuation and post-resume action selectivity; outputs, statistical dashboards, and experiment reports remain **outside** that entity.

This carries the valuable part of the old gate analysis into the real sensorimotor question: **does internal organization produce an action whose specific consequences shape future selection, and does that change survive continuation?**

## 7. Source coverage of the current research

The additional `sensorimotor_experiments_index.json` is a *filename inventory*, not a substitute for code or experiment results. It identifies concrete historical candidate paths under `Actuation_Intent_Trace_Experiments`, `Afference-Reafference_Experiments`, and `Efference_Experiments`. In particular, an older `vdm_keyboard_intent_trace_v8_terminal_intent_cli_gain_inputset` suite lists `contingency_episodes.jsonl` and `world_feedback_events.jsonl` in several runs. Those should be inspected from actual bytes before concluding anything about contingency learning.

No current accepted Mirum runtime working-tree source was included in this particular ZIP. Therefore the new scripts here deliberately analyze the historical package in isolation and do **not** claim to be integrated into the modern source or to have run a modern native-action experiment.

## 8. Next decision

Approve a **prospective** action-contingency experiment, separately preregistered, on the current accepted runtime lineage. The proposal is in `SMA01_PREREG_PROPOSAL.md`. Do not transfer historical PCA/Granger/O-information thresholds or fit a current-run decision rule retrospectively. The immediate next input needed for source-level integration is the current accepted working-tree snapshot plus one modern sensorimotor event trace with action identity and reafferent consequence.
