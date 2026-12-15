# Four Independent Complex-Adaptive Signatures: Mirum Transfer Assessment

**Version:** 0.1 | **Date:** 2026-10-08 | **Disposition:** Read-only source review and historical table audit. No Mirum runtime, engram, Germ, or sensorimotor experiment was modified.

## Executive conclusion

The February 2026 Four Proofs program is a useful source of **four complementary observational instruments**, not an obsolete detour. It identified recurrent hub coalitions, temporally structured activity, input-associated structural basins, and settling *relative* territory-mass distributions in a 1,000-node, zero-training VDM Runtime. The present sensorimotor program can reuse these as **read-only state measurements** aligned to afference, action selection, executed efference, and reafference. The primary outcome must remain **action-contingent learning and retained behavioral adaptation**, not the reappearance of a dynamical signature alone.

The archive's integrity manifest is complete (32/32 matching SHA-256 and byte length). The included snapshot metrics and telemetry tables support substantial reanalysis. The raw `state_*.h5` checkpoints and original JSONL slices are referenced but not present in this ZIP, so full source-to-state regeneration cannot be claimed.

### Historical run provenance

| Quantity | Audited value |
|---|---|
| Run identity | `new_1kN_20260204_142311` as stated in paper |
| Neural nodes | 1,000 |
| Per-tick telemetry | 29,177 rows, `endo_tick` 0–29,176, 89 columns |
| Missing scalar samples | 184 (recorded as NaN, with interpolation for the PSD procedure) |
| Connectome summary checkpoints | 485 rows, `endo_tick` 60–29,160 |
| Snapshot cadence | Nominal 60 endogenous ticks; one 120-tick gap ending at tick 13,500 |
| Nominal historical rate | 10 ticks/second per historical paper; not a model-internal clock requirement |
| Package manifest | 32 entries verified, 0 mismatches |
| Raw connectomes included? | No: derived `snapshot_metrics.csv` only |

The PDF documents the four results as an **instrumented observational program**. The four statistics use distinct mathematical measurements but share a single run; the word “independent” therefore means *measurement family*, not statistically independent causal replication.

## Audit findings by proof

### P1: Hub-set recurrence (reproducible, with one RQA implementation correction)

- For top-20 out-degree identities over 485 snapshots, the mean off-diagonal Jaccard coefficient recomputes to **0.076070**, versus **0.117179** for consecutive snapshots.
- There are **17** qualifying far pairs (`J >= 0.6`, at least 50 snapshot indices apart). Maximum recorded separation is **6,480 endogenous ticks**.
- **All 17** qualifying far pairs occur *within* the sparse/high-Gini basin; **zero** cross the historical structural-basin division. For pairs separated by at least 50 snapshots, mean Jaccard is **0.10967** within the same basin versus **0.01172** across basins.
- Therefore the strongest historically observed reinstatement is **context-/regime-conditioned**. This is useful, not an invalidation: a recalled action-affordance configuration might appropriately recur when the corresponding environment returns.
- **Implementation correction:** `scripts/02_four_proofs.py` computes diagonal-line numerator only from the *upper* triangle of a symmetric recurrence matrix, while dividing by recurrence points from *both* triangles. The archive's DET = **0.243959** at threshold 0.3 matches this computation. With a symmetric numerator under the same recurrence-point denominator, DET = **0.487917**. RQA recurrence rate **0.00740394** remains unchanged. This is a metric-definition/implementation defect, not a rejection of the 17 original Jaccard hits.

**Transfer:** In sensorimotor work, condition recurrence on *re-exposure to an affordance, environmental cue, action identity, and observed consequence*, using persistent neuron identities after checkpoint restore. Test whether a specific structurally identified coalition is reinstated more strongly than in matched alternative contexts. Carry edge-weight changes and local neighborhood structure alongside hub IDs; do not require a fixed “memory hub.” Normalize hub selection by node count or vary top-K in preregistered sensitivity checks.

### P2: Spectral scaling and threshold avalanches (PSD exact, summary-generator drift)

- Original historical Welch settings: 2048-sample segments, 1024 overlap, `firing_var` after tick 500; nominal 10 samples/sec and fit band 0.1–1.0 Hz.
- Direct recalculation returns **beta(firing_var) = 0.9794338049028677**, agreeing with the archived **0.9794338049028428** to floating precision. `active_edges` and `active_synapses` PSD slopes also reproduce (~**2.191914** and **2.191813**).
- The archived avalanche summary gives 456 firing-var bursts with size exponent 1.43346 and 111 active-edge bursts. The included `02_four_proofs.py` definition applied to the included table produces **457** and **112**, with nearby but unequal exponents. Thresholds also differ (`firing_var` ~0.000332783 vs archived ~0.000332304; `active_edges` 7,887 vs archived 7,881). This is a **historical result-table/pipeline mismatch** requiring exact version/selection reconciliation before claiming full deterministic reproduction of every P2 statistic.
- A broad temporal signature does not diagnose learning or criticality by itself. Keep the original nulls, threshold-sensitivity analysis, and across-window checks.

**Transfer:** Use PSD, burst-size, and burst-duration measures as *activity-state instruments* during no-op, action, reafference, retention, and reversal conditions. Measure in endogenous ticks first; convert to exogenous frequencies only for observational comparisons with actual measured cadence. Do not feed exogenous clock time back into internal phase dynamics as a condition of the meter.

### P3: Bistable structural organization (verified source tables; Gini definition reconciliation)

- Archived clusters: **375** sparse/high-Gini snapshots (mean degree 14.877957, shifted Gini 0.907155, input-present rate 0.98933), versus **110** dense/low-Gini snapshots (mean degree 21.035564, shifted Gini 0.769161, input-present rate 0.18182).
- Archived dwell table exhibits **9 segments and 8 transitions**. Cluster means are correctly stored in the package. The bundled `02_four_proofs.py` draws a KDE surface; it **does not regenerate** the archived GMM cluster or dwell-summary CSVs.
- The `01_compute_snapshot_metrics.py` implementation computes Gini on `out_degree - min(out_degree)`. This is a *shifted* Gini, not the conventional Gini of nonnegative original out-degree. Algebraically, for mean degree `mu` and per-snapshot minimum degree `d_min`: `G_raw = G_shifted * (mu - d_min) / mu`.
- If the sparse and dense basins have minimum degrees of approximately **6** and **9**, respectively, applying that conversion to all snapshots gives mean raw Ginis **0.540586** and **0.439958**, reconciling the values ~0.5403 and ~0.4404 in the separate *Phase Transitions and Metastable Regimes* paper. These particular minimum degrees are **inferred reconciliation hypotheses**, not directly observed here: the original CSR snapshots are needed to verify them.
- The input association is very strong, so the historical pair of basins cannot independently distinguish externally driven mode shifts from learned endogenous action-selection regimes.

**Transfer:** Compute **standard out-degree Gini (no minimum subtraction)** and per-node edge density on the new baseline. Keep any shifted variant under a distinct field name. Analyze state occupancy and transition likelihood conditioned on executed action and its reafferent consequence, not only the presence of incoming sensory data. Fit/compare regimes on matched input schedules and structural budgets. Never reuse fixed 1k numerical thresholds blindly on a 5k or other-scale organism.

### P4: Hellinger/Fisher-speed proxy (exactly reproduced; stronger normalization confound identified)

- Hellinger distances between successive **normalized five-territory mass distributions** reconstruct the archived table to numerical precision (max absolute difference ~`1.7e-16`).
- First fifth median = **0.00506975**; last fifth median = **0.00152916**, a **3.3154x relative decline**.
- The underlying *total* territory mass **never decreases** in this series. Of 484 successive differences, **481 are exactly +3,840 mass units**, 2 are +3,776, and 1 is +7,680 (one skipped cadence). Absolute L1 mass change likewise has median **3,840** in both early and late fifths.
- Median total mass rises from **188,160** in the first fifth to **1,681,856** in the last fifth, or **8.94x**. Much of the smaller normalized Hellinger distance is therefore consistent with *dilution by a growing denominator*, not a reduction in absolute structural updating.
- The proper archived interpretation is **redistribution and increasing stability of normalized territorial proportions**. It is *not* evidence on its own for finite-resource learning, retention, or slowing absolute plasticity.

**Transfer:** Keep Hellinger distance but pair it with absolute edge/weight/territory changes, total budget, turnover, and behavioral retention. Test both **constant-resource remodeling** and growth-permitted historical conditions. A successful finite-resource organism may exhibit sustained absolute turnover with stable long-range action competence: a low Hellinger number is not itself a success criterion.

## Connection to the rest of the cognitive-runtime papers

The historical results have a natural instrumentation architecture when supplemented with the other supplied papers:

| Other paper | Portable instrument | Strict role |
|---|---|---|
| *Predictive Feature Architectures for Self-Supervised Say-Events* | `b1_z` motor-aperture readout, time-split classification, duty-cycle/precision curve | Separates **whether** an actuation event occurs from **which action/content** is selected. Its near-perfect same-event gate prediction does not establish learned action selection. |
| *Dynamic Phase-Space Signatures and Principal-Component Shifts* | PCA trajectory, displacement and microstate Markov eigenmodes | Detects endogenous reconfiguration around **selected/executed actions and sensory consequences**; PCA labels are observational, not ontological state assignments. |
| *Integration–Segregation Balance* | TC, DTC, O-information, MIP singleton identity | Determines whether the sensor-to-action interface becomes functionally integrated or segregated. Compare identical channel definitions and estimators across organisms before reading differences as developmental change. |
| *Causal Density Dynamics and Markov Entropy* | Directed predictability graph and macrostate occupancy/entropy | Detects changes in influence structure, but causal claims about reafference require direct counterfactual action/outcome interventions. |
| *Emergent Criticality and Avalanche Scaling* | Independent criticality checks | Controls for activity collapse, burst-like drive, and spectral changes during motor experiments. |

These are **external scientific instruments**. Training an *offline diagnostic classifier* on telemetry is not training the Mirum organism; such an instrument must never be wired in as an undeclared policy, decoder, controller, or learning rule.

## Recommended target: the full causal sensorimotor chain

The primary observable chain should be:

`afferent frame -> endogenous organism state -> candidate/selected action -> executed motor event -> environmental change -> reafferent frame -> subsequent organism state -> retained behavioral consequence`

Record `endo_tick` and an in-tick sequence identifier for endogenous ordering. `exo_timestamp_utc`, `exo_time_s`, and `exo_dt_s` are provenance and performance telemetry, not automatic organism-state variables or externally imposed endogenous clocks. Persist only actual necessary organism state in the engram; telemetry/logs/analysis outputs remain sidecars outside the organism. The Germ remains the immutable genesis identity/material.

**Operational hierarchy:**

1. **Action-outcome competence and retention**, evaluated against action-uncontingent, shuffled-feedback, and frozen-plasticity controls. This is the primary causal test.
2. **State reinstatement conditional on context**, using P1 and PCA, with structural budget and identity continuity verified.
3. **Transition dynamics and state flexibility**, using P3 and Markov/Granger instruments, conditioned on matched external stimulation and motor policies.
4. **Activity-regime maintenance**, using P2 plus integration/segregation meters and explicit negative controls.
5. **Bounded structural remodeling**, using P4 paired with absolute change, structural turnover, and stable resource accounting.

The sequence is *a measurement priority*, not a proposed rewrite of the internal learning architecture. Run all measurements read-only against the accepted current source and its experimental outputs. Verify provenance before interpreting differences with this February 2026 lineage.

## Next executable research unit

**PROPOSED, not authorized:** `MIRUM-SM-FP01`, a matched, read-only sensorimotor re-analysis plus a single preregistered contingency/retention comparison. See `PROPOSED_PREREG.md` for trial design, controls, outcome definitions, required telemetry, and gating. Do not change the runtime or an organism engram as part of the historical audit.

## Reproduction and status

The companion `audit_four_proofs.py` reads the ZIP in memory, verifies the manifest, recalculates P1/P2/P4, audits archived P3 groups, and emits machine-readable `AUDIT_RESULTS.json`. Integrity, P1 counts, PSD slopes, and P4 distances pass; the historical avalanche count/threshold mismatch is **retained explicitly**, not hidden or described as passing. Use this as a **historical baseline/transfer review**, not as a claimed new multi-seed replication.
