# Mirum / VDM Runtime: Cognitive-Instrumentation Reuse Review v0.1

**Status:** Read-only archival review and implementation proposal, not a change to the accepted runtime, organism, or engram.  
**Historical source:** `Causal_Density_Dynamics_and_Markov_Entropy_in_Artificial_Cognition_FULL_PACKAGE(1).zip` and the companion cognitive-runtime papers.  
**Research question:** Which already-built cognitive meters can reveal whether native sensorimotor activity is organized, differentiated, learned, retained, and causally contingent rather than merely emitted?

## 1. What was actually inspected

The 2026 causal-density package contains an eleven-page PDF, 13 figure PNGs, 24-column unified 15,040-row tick table, derived regime-annotated table, six-channel Granger matrices, macrostate summaries and stationary distributions, sliding-window TC/DTC/O and MIP data, predictive-MI tables, spectral/rolling tables, a reproduction script, a nested topic-analysis ZIP, and a manifest. There are 60 files, of which 59 are tracked. All 59 tracked hashes and sizes match and ZIP CRC passes.

The original paper reports conditional lag-5 Granger relationships for `entropy`, `complexity`, `firing_var`, `reward_mean`, `td_error`, and `void_unique`. Its reported causal density at alpha 0.01 is 0.800 (E1; 24/30 links), 0.300 (E2; 9/30), 0.466667 (E3; 14/30). This can be independently recomputed from the packaged per-epoch p-value and significance matrices. Five directed relationships remain present at all three epochs: `entropy -> td_error`; `firing_var -> reward_mean`; `reward_mean -> entropy`; `reward_mean -> firing_var`; `void_unique -> td_error`.

The reported stationary Markov entropy is 1.562667 (E1), 0.099688 (E2), and 0.667536 bits (E3), with effective occupied state counts approximately 2.954, 1.072, and 1.588. These quantities were independently recomputed from the included stationary probabilities. The *reported* entropy rates are 0.143403, 0.099460, and 0.073750 bits/update. Their transition matrices are **not** in this package, so the rates have not been independently recomputed.

**Interpretation:** E3 shows recovery of stationary occupancy entropy but a lower reported transition entropy rate. Diverse possible states and predictable movement between states are distinguishable measurements, not a single scalar to maximize.

## 2. Reproducibility grades and discovered hazards

| Check | Outcome | Consequence |
|---|---|---|
| Archive SHA-256, sizes, ZIP CRC | PASS | Archived files intact |
| Conditional Granger counts vs packaged p-values | PASS | Published density values recoverable |
| Stationary entropy and effective states from `pi` | PASS | Published stationary entropies recoverable |
| Original figure replay | PASS after reconstructing `tables.zip` | All 13 PNGs pixel-identical; 12 differ only in PNG byte encoding or metadata |
| Original derived-table replay | PASS numerically | Five CSVs byte-identical; sixth differs only by `0.466667` vs full floating-point representation |
| One row per endogenous tick | FAIL | 15,040 rows but 15,009 distinct legacy `t` values; 31 IDs repeat |
| Monotone exogenous provenance timestamp | FAIL for archived table | 23 reversals, largest ~74.355 seconds, in/near repeated-tick region |
| Binary `has_text` semantics | FAIL | 5,795 rows have values other than 0 or 1; appears to carry counts, not strictly a flag |
| Full replay directly from README | BLOCKED by packaging omission | Script requires absent `tables.zip`; README also points to nonexistent `upstream_packages/` tree |
| Refit original Granger estimators from raw observables | NOT DEMONSTRATED | Reproduction script consumes already-derived Granger matrices |
| Refit original macrostate transition models | NOT DEMONSTRATED | Transition matrices and complete coarse-state generation specification absent |

**Important:** The repeated ticks (`325861` through `325891`) include **different internal-state measurements**, not merely byte-identical row duplication. The provenance timestamps jump back and forth in that neighborhood. These records are near the epoch-label boundary in the windowed tables. Do not drop, average, reorder, or merge them automatically. The original paper's precomputed matrices are intact; whether the upstream estimator was affected is undetermined until the upstream derivation is traced.

The epoch-labelled sliding windows differ in sample extent (E1 178, E2 43, E3 69 windows, at stride 50), so a fixed-p-value causal-density difference may be influenced by unequal power in addition to a genuine shift in predictability. A modern matched-horizon analysis should include effect-size and held-out predictive-gain estimates, not rely on significant-link counts alone.

## 3. Legacy-to-current observation semantics

Legacy source columns are observables, **not** internal control inputs. Before binding a current runtime telemetry field to any published channel, confirm the present producer and its mathematical definition. In particular:

| Legacy name | Observed quantity in archive | Contemporary measurement target | Mapping status |
|---|---|---|---|
| `t` | Tick identifier; 31 IDs duplicate | `endo_tick` | Conceptual mapping only; must guarantee unique updates |
| `ts` | Absolute timestamp; 23 reversals in archive | `exo_timestamp_utc` | Provenance only; not a dynamical driver |
| `entropy` | Granger analysis channel | Defined connectome entropy / field entropy | Formula and normalization need producer audit |
| `complexity` | Granger analysis channel | Regime/complexity summary from native updates | Formula needs producer audit |
| `firing_var` | Internal variability | Population / specialization firing variability | Formula needs producer audit |
| `reward_mean` | Reward-like scalar | Measured endogenous valuation or feedback statistic, if present | Do not invent missing reward channel |
| `td_error` | TD-like scalar | Real prediction-error or feedback discrepancy, if present | Must not rename a generic difference as TD error |
| `void_unique` | Traversal/novelty-like channel | Validated sparse scout-visit diversity | Not a direct alias until checked |
| `has_text` | Misnamed non-Boolean aggregated field | Typed emitted-event count | Must normalize/derive with explicit semantics |

`exo_time_s` and `exo_dt_s` may be recorded for external runtime performance and provenance, but no measurement bridge is authorized to make exogenous clock continuity a persistence dependency or internal cognitive phase driver. `endo_time` should be used only if there is a separately established endogenous continuous coordinate with units.

## 4. Reuse matrix across the cognitive-runtime papers

| Existing paper / meter | Reusable function | Current sensorimotor application | Boundary on interpretation |
|---|---|---|---|
| **Causal Density / Markov Entropy** (this package) | Conditional predictive graph; macrostate occupancy, transition entropy, dwell | Differentiate afferent drive, native motor release, reafferent feedback, and feedback-linked plastic change | Predictability is not intervention causality; no implication that higher CD is better |
| **Dynamic Phase-Space / PCA** | PC displacement, effective dimensionality, slow Markov modes | Detect state transitions before native actions; compare contingent and yoked outcomes | Offline projection; PCA coordinates are not organism state variables |
| **Predictive Feature Architectures for Say-Events** | Motor-aperture timing readout; prospective gate calibration | Separate endogenous selection from release mechanism | Same-tick `b1_z` nearly predicts its associated release; this does **not** establish learned action sequencing |
| **Integration–Segregation / TC-DTC-O / MIP** | Which observed channels remain coupled or separate | Determine whether sensory signals, specialized scouts, motor intent, and returned feedback form differentiated functional coupling | O-information is estimator-, channel-, and run-specific. Do not mix its signs across studies without matching provenance |
| **Phase Transitions / Metastable Connectomes** | Edge-count vs out-degree Gini plane; dwell/basin transitions | Measure structural regimes during exploration, action acquisition and post-feedback adaptation | Basin labels like “reading” or “integration” are historical context labels, not native motor plans |
| **Four Complex-Adaptive Signatures** | Hub recurrence; Hellinger displacement of normalized territory mass; spectral controls | Measure persistent reorganization vs undirected churn without expanding engram | Checkpoints/statistical readouts are external artifacts, not organism state |
| **Emergent Criticality / Avalanches** | PSD β, burst size/duration and surrogate controls | Monitor responsiveness and adaptive range while conditions change | Heavy-tail/criticality metrics do not certify motor competence |
| **Complexity Metric Dashboards** | Cheap multi-dial rolling analysis | External CPU-budgeted monitoring during controlled fixtures | A dashboard is an instrument, not a consciousness or learning score |

The 5,000-neuron Aura inventory reports **different causal-density and information-theory values** from this 15,040-row historical package. Treat them as separate evidence lineages unless run identity, observable definitions, epoch boundaries, and estimator configurations are shown to match. Do not splice their epoch series into one developmental trajectory.

## 5. The research bridge: measure what native control adds

### A. Afference -> endogenous processing -> efference -> reafference

The current goal is **action-contingent learning and retention**. Existing instruments can distinguish transitions in organism dynamics around (1) a controlled sensor input, (2) an internally generated motor candidate, (3) actual actuator release, (4) resulting environmental feedback, and (5) subsequent organism restructuring. This is not a proposal to train a control model or install a logistic predictor inside Mirum.

Recommended **read-only external event schema** (adapt to authoritative producers rather than hardcode placeholder names):

- **Identity/provenance:** germ hash, runtime/source hash, engram schema/version, experiment condition, independent replica ID, `endo_tick`, optional `exo_timestamp_utc`.
- **Sensory boundary:** typed afferent event, origin, port, value/feature reference, and source episode ID.
- **Endogenous physiology:** sparse connectome summaries, active territories and normalized masses, typed scout population counts/activity by specialization, eligibility/plasticity deltas where naturally produced.
- **Motor path:** precursor/selection event distinct from release, selected native action, effective actuator event, suppressed/proposed controls when actually available.
- **Reafference:** feedback provenance tied to the emitted action and environment outcome; action-to-feedback lag in **endo_ticks**.
- **External performance:** exact task success/failure, action-outcome contingency, state retention after reload, native sequence correctness; compute entirely outside engram.

In the accepted current scout design, one `scouts.walkers` population is distributed over the nine persistent specializations. Instrument these typed counts and outcomes **through the actual scout owner**; do not restore or simulate a second generic traversal population. Keep sparse aggregation branch-local or event-driven. No global neuron scan is justified for these meters.

### B. Separate three evidence levels

1. **Dynamics:** the organism has temporally and spatially organized activity, reconfigurable macrostates and nontrivial telemetry dependence.
2. **Native action contingency:** a motor decision made by the organism causally changes the sensed environment, and the resulting feedback influences subsequent native selection, beyond matched controls.
3. **Retained adaptation:** improvements and the relevant internal causal capacity survive an engram save/reload or controlled interruption, without importing logs/outputs as state or continuously increasing organism storage by accumulating trace history.

The historical papers provide sophisticated meters for level 1 and parts of the experimental toolkit for levels 2–3. They do not substitute for the behavioral and persistence experiments needed to close levels 2–3.

### C. Measurable tests to run **after** preregistration approval

- **Equal-length windowed conditional directed predictability:** pairwise/conditional predictive gains with lag sweeps, held-out error reductions and autocorrelation-preserving surrogates; keep condition/sample-size matched.
- **Markov state/transition analysis:** fit coarse states on endogenous telemetry only; lock the fit to the training condition; compare occupancy entropy, entropy rate, dwell/return times and transitions in held-out conditions.
- **Action-event aligned traces:** report pre-proposal, proposal-to-release, release-to-reafference and post-feedback changes; distinguish same-update gating correlations from earlier native state predictions.
- **State retention:** paired reload versus cold-start using matched germ/initial conditions; verify retained action policy improvement, not merely serialized engram byte count.
- **Structured negative controls:** yoked/shuffled feedback, sensory-only exposure, and actuator-disabled or emission-only controls where a fixture genuinely supports them.

No one metric is the acceptance criterion. The decisive outcome is a persistent, counterfactually discriminable improvement in endogenous action selection.

## 6. Existing experiment-index leads (not source validation)

The separately supplied **2026-09-29 directory index** contains likely landing zones for experimental comparison, including:

- `Afference-Reafference_Experiments/keyboard/` and `Afference-Reafference_Experiments/vdm_keyboard_intent_trace_v8_full_neural_telemetry/`
- `Afference-Reafference_Experiments/intent_shuffle_probe/` and `Afference-Reafference_Experiments/vdm_anti_reafference_inverted_witness/`
- `Efference_Experiments/Actuator_and_Aperture_Experiments/`

These are **indexed historical paths only**. Their current contents and compatibility with the accepted working-tree lineage have not been verified. They are suggested inspection targets rather than evidence that a native experiment has already passed.

## 7. Next implementation decision

Prepare an explicit preregistration for a **read-only sensorimotor causal atlas** around the accepted modern source tree (see `PREREG_PROPOSAL_MIRUM_CDM_001.md`). The first step after approval is a source-level mapping of the actual telemetry producers and engram schema, not adding guessed API calls or refactoring the organism. Instrumentation must preserve causal state and follow current source lineage; the original paper's code should not be transplanted wholesale into the runtime.

### Reusable command

```bash
python audit_causal_package.py '/path/to/Causal_Density_Dynamics_and_Markov_Entropy_in_Artificial_Cognition_FULL_PACKAGE.zip' --json-out audit_results.json
```

This utility uses only Python's standard library, reads the ZIP without extraction, verifies the files/Granger tables/Markov entropy directly, and reports known chronology and reproduction issues. It neither mutates the archive nor the Mirum runtime.
