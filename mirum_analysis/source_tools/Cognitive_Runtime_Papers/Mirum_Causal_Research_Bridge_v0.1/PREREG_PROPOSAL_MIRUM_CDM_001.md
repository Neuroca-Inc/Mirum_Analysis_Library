# MIRUM-CDM-001: Native Sensorimotor Causal Atlas

**Status:** PROPOSED / AWAITING RESEARCH APPROVAL. Not executed and not authorized to modify the runtime.  
**Source baseline:** The currently accepted VDM Runtime working-tree lineage, to be hash-verified before binding. Do not substitute a stale branch or historical experiment checkout.  
**Relevant prior instrument:** Causal Density Dynamics and Markov Entropy in Artificial Cognition; companion PCA, MIP/O-information, say-gate, and criticality instruments.

## 1. Objective

Test whether the accepted native sensorimotor path produces feedback-contingent, retainable adaptation that can be distinguished from stationary gating, mere exposure, external decoder selection, and uncontrolled dynamical drift. Use historical cognitive metrics as **read-only external observables** to characterize the physiology of successful or failed trials, not as objectives that drive the organism.

## 2. Preconditions to freeze before running

1. Confirm the authoritative source SHA and actual imports/call graph for afference, nine-specialization `ScoutPopulation`, native efference, actuator, reafference, plasticity and engram serialization.
2. Map real event schemas to the minimal columns in the accompanying reuse review. No invented names, fixed root paths, or blind aliases.
3. Confirm saved engrams contain all causal organism state but no historical logs, reports, figures, or experimental scores. Germ identity/configuration/hash remain immutable. External provenance coordinates stay outside the causal persistence burden.
4. Freeze task fixture, germ/initial-state matching, sample sizes, observation window length, lag ranges, significance threshold, holdout partition, and metric code **before measuring outcome**. Choose resource bounds that fit an 8-GB, CPU-only laptop; analyze only selected sparse/event streams.
5. Freeze expected failure interpretations and audit the experimental controls with an isolated dry run. The dry run tests instrumentation fidelity, not the primary learning hypothesis.

## 3. Proposed experiment arms

- **C: contingent:** Native emitted actions yield their actual corresponding sensory consequences.
- **Y: yoked:** Same external feedback distribution/exposure budget, but feedback is decoupled from the replica's own actions.
- **S: sensory-only:** Matched sensory exposure while the actuator-to-environment effect is disabled and tracked honestly.
- **R: restore:** After the acquisition episode, restore the saved causal engram into the supported runtime and repeat the held-out fixture without replaying historical outputs/logs as input.

Use identical initial-causal-state provenance and matched computational budgets for C/Y/S. If an arm is infeasible under the current fixture or would change active organism state by instrumentation itself, revise and reapprove the preregistration before executing.

## 4. Primary endpoints (learning, not just activity)

**P1, action contingency:** Held-out task success or correctly sequenced actions in C must exceed Y under the preregistered paired comparison, with a directional confidence interval excluding zero and an accepted randomization test. A simple correlation between a gate pulse and an emitted action does not meet P1.

**P2, retained adaptation:** The restored organism R must retain a prespecified proportion of C's held-out improvement over cold-start matched controls, without importing telemetry/training traces into its state. The exact fraction and trial count must be frozen from independent pilot baselines before approval of the definitive test.

**P3, endogenous mediation:** The action-contingent effect must show a temporally ordered pathway through actual sensed return events and subsequent native policy/state changes, rather than arising exclusively from decoder mapping, fixture shortcuts, or same-update threshold selection. Compare C against the counterfactual Y/S arms.

## 5. Secondary descriptive instruments

- Conditional Granger graph **and** out-of-sample predictive gain, with equal-length windows and block/circular surrogates preserving relevant serial structure; lag measured in `endo_tick` units.
- Markov stationary entropy, transition entropy rate, dwell/return spectrum. Fit state partitions without future-label leakage; separate diversity of occupied states from transition unpredictability.
- Read-only PCA displacement / effective dimension around action proposals, motor release and reafferent returns.
- Read-only TC/DTC/O/MIP estimates on verified common observables with a fixed estimator; do not force signs or claim direct phenomenology.
- Sparse structural order parameters (active-edge count, node-degree Gini where efficiently available, normalized territory-mass Hellinger step), with fixed checkpoint cadence.

The **direction** of secondary changes is exploratory. No post hoc selection of the secondary indicator that best agrees with behavioral success may turn it into a primary endpoint.

## 6. Mandatory negative and provenance controls

- One uniquely identified organism update per `endo_tick`; attach multiple I/O events via event IDs instead of repeating a tick-state row.
- Preserve `exo_timestamp_utc` and optional `exo_time_s` only as external observation/provenance coordinates. Neither is a causal internal oscillator or a reason to reject a valid engram.
- Distinguish actions considered, selected, emitted and successfully effected where corresponding runtime events actually exist.
- Keep the nine persistent scout specializations, their single shared population budget and native traversal ownership intact.
- All snapshots, CSVs, reports, figures, classifier fits and scores are **outside** engrams.
- Avoid whole-connectome matrix construction and global scans: sparse counters and event-bounded readouts only.
- No state mutation in the instrumentation sidecar; capture read-only views or emitted events at existing producer boundaries.

## 7. Stop conditions and documentation

Stop the specific run or analysis, not the organism itself, on unresolvable event-order identity problems, mismatch to accepted source SHA, absent action-feedback provenance, or violation of predeclared resource budget. Preserve the accepted state. Do not silently choose an imputation rule, merge engram content with logs, or issue destructive commands.

**Decision required before implementation:** Approve or amend MIRUM-CDM-001's endpoints and fixture selection; then perform the source binding and record a separately hashed implementation plan under the project's research control workflow.
