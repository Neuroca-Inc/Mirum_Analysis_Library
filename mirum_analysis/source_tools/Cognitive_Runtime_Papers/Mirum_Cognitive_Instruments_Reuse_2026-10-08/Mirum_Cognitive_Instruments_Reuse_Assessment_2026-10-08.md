# Mirum Cognitive Instruments: Recovery and Sensorimotor Reuse Assessment

**Version:** 0.1, October 8, 2026  
**Status:** Completed read-only recovery and historical numerical audit; sensorimotor transfer is a research proposal, **not** an accepted runtime change or a claimed new result.  
**Package:** `Integration_Segregation_Balance_Lietz(1).zip`  
**Source archive SHA-256:** `a8974f8e78451a7fe58570d10ac03b724329857136240455ad6decdcb6e2c3de`

## 1. Decision

**Recover the earlier cognitive instruments as read-only analysis sidecars, then connect them to the existing sensorimotor experiment traces.** Prioritize action-contingent reafference, state-dependent selection, retained adaptation, and action sequencing as *behavioral* tests. Use TC/DTC/O, MIP, PCA/Markov transitions, structural metastability, and directed predictability as explanatory covariates, not as substitutes for those tests and not as variables the organism is forced to maximize.

The immediate package is a real working analytical asset: 15,040 rows of historical runtime observations, 291 archived TC/DTC/O windows, 146 MIP windows, auxiliary time series and regime data, five principal figures plus two supplementary figures, and an executable historical rendering/summary script. It does not itself contain a contemporary Mirum runtime snapshot or current sensorimotor trace bytes.

## 2. Historical findings that were rechecked

| Historical observable | Baselines E1+E3 | Plateau E2 | Exact interpretation |
|---|---:|---:|---|
| TC mean | 6.039634 nats | 4.789828 nats | Less dependence among selected telemetry channels in E2 |
| O-information mean | +3.419083 nats | +1.897956 nats | Reduced *redundancy-dominated* high-order dependence in E2, not generally synergy-dominated E2 |
| Negative-O windows | 1/247 (0.4%) | 4/43 (9.3%) | Negative-O windows are enriched in E2 but remain uncommon |
| Most frequent MIP singleton | TD-error | Text-word emission | The selected weak partition shifts with the entropy-defined epoch |

The exact table relation `O = TC - DTC` has maximal absolute discrepancy `1.3322676295501878e-15`. The 500-row TC/O windows move by 50 rows, producing 90% overlap. To check the primary direction without adjacent-window overlap, select every tenth window at each of ten possible offsets. **All 10/10 selections preserve E1+E3 > E2 for both TC and O**. This checks sign robustness, not statistical independence across runs and not mechanistic causation.

**Observation-coordinate caveat:** The historical unified table has 15,040 rows, but its legacy raw `t` field has only **15,009 distinct values**: 31 tick IDs each occur twice, and their rows can have different state measurements. The distinct `tick_idx` field enumerates the 15,040 table rows. A new adapter must not blindly equate either legacy field with the modern unique `endo_tick` coordinate. `has_text` also has values beyond 0 and 1, so it must not be treated as Boolean without explicit conversion.

**Cross-era contrast:** This older package records positive O in 286/291 windows; the separate 5k-neuron Aura Distinction Inventory reports O negative in every analyzed window. Treat that as a high-value comparative *question*, not proof of development or a contradiction until signal sets, estimator, normalization, windowing, and run lineage are matched. Aura's additional speech/decoder findings are not imported as proof of native motor learning.

## 3. Recoverability and reproducibility

The archive has 53 file entries. The historical `PROVENANCE_manifest.json` lists 53 files: **51 pass exact byte/hash/size verification**, `SHA256_MANIFEST.json` is absent, and the shipped `README.md` differs from its recorded size/hash. The historical reproduction script requires `upstream_packages/tables.zip`, `upstream_packages/consciousness_package.zip`, and `upstream_packages/regenerated_missing_figures.zip`, but these paths are not shipped in that layout.

The included recovery script constructs those three expected inputs *solely from original bytes in the package*, without changing the historical analytical source or the supplied archive. The historical script then runs successfully. Five derived tables match exactly when loaded as numerical data; the sixth differs by at most ~`6.66e-16` due to floating-point representation. All six match within `1e-12`. The seven published figure files are successfully produced: the two supplementary images match byte-for-byte; the five main figure PNG hashes differ in this plotting environment.

**Important boundary:** This regenerates summaries and plots from the archived `window_TC_DTC_O.csv` and `mip_integration_timeseries.csv`. The underlying first-pass estimator that generated those information-theory tables from the raw trace is not present in the reproduction script. Thus reproducibility is restored at the *derived-table/figure* tier, not at a full raw-telemetry-to-all-measurements tier. That missing bridge is an implementable instrument-recovery task.

### Reproduce locally

```bash
python mirum_isb_recover.py \
  --archive 'Integration_Segregation_Balance_Lietz(1).zip' \
  --out-dir ./mirum_isb_audit \
  --reproduce
```

Requires `numpy`, `pandas`, and `matplotlib`. Output stays in the chosen audit directory; no runtime or engram modifications occur. `mirum_isb_audit.json` contains the detailed hashes, empirical checks, and table-match results.

## 4. Reusable instruments across the older cognitive-runtime papers

| Priority | Original instrument | Historical anchor | High-value current use |
|---|---|---|---|
| 1 | **Integration–Segregation**: TC, DTC, O, MIP | Legacy window-level dependency and changing singleton identity | Compare neural/afferent/efferent/reafferent channel integration *around* actual actions; identify which boundary weakens or strengthens after contingent feedback |
| 1 | **Predictive Feature Architectures for Say-Events**: gate readout | 1k scalar run: `b1_z` dominates prediction of *when* forced text actuation occurs (AUC ~0.9994 for internal feature model) | Keep *motor release timing* analytically separate from *which action is selected* and *whether that selection adapts* |
| 1 | **Dynamic Phase-Space Signatures**: PCA, effective dimension, Markov transitions | 1k run: mean PC displacement 6.05 at regime changes vs 5.05 otherwise | Detect whether world feedback reorganizes latent state, not merely overall firing amplitude; compare sequence-locked trajectories |
| 2 | **Causal Density and Markov Entropy**: conditional Granger, H(π), H-rate | Separate 15,040-row analysis: Granger densities 0.80, 0.30, 0.47 across E1/E2/E3 | Measure whether action history improves out-of-sample prediction of reafference and subsequent policy; require controlled action interventions before calling it causation |
| 2 | **Phase Transitions and Metastable Connectomes**: edge count, out-degree Gini, dwell times, basin transitions | Primary 1k run: two structural basins with context-linked transitions | Track action-linked transitions, dwell distributions, and resilience of productive regimes without declaring either basin intrinsically better |
| 2 | **Four Complex-Adaptive Signatures**: hub recurrence, information-geometric speed proxy | Hub-set far recurrence and Hellinger territory-distribution relaxation | Study retained internal organization after experience without requiring engram growth or monotonic structural change |
| 3 | **Complexity Metric Dashboards**: permutation entropy, LZ, PSD, DFA, EPCI | Historical log-based multi-metric regime dashboard | Identify stereotyped loops, random chattering, or rich dynamics during adaptation; treat as diagnostic panels only |
| 3 | **Emergent Criticality/Avalanche Scaling**: spectrum, burst size/duration, surrogate tests | `firing_var` PSD β≈1.04, avalanche size α≈1.46 in a measured window | Determine whether action-contingent interaction shifts dynamic range while preserving nontrivial response structure; exclude shuffle/threshold artifacts |

These are instrument transfers. Historical results from different scales, run dates, and analysis definitions are not pooled into a single homogeneous longitudinal dataset.

## 5. Proposed native sensorimotor application: four tests, with negative controls

**These are proposed gates, not completed tests or permission to modify the accepted runtime.** All thresholds, horizons, observable selections, seeds, and lineage identifiers should be locked before active experiments. Comparisons use matched initial states and an explicit action/reafference trace.

### P1. Native action contingency

- Start from matched initial Germ/engram state and identical experiment inputs. Run an **active contingent world** condition, a **passive observation** condition, a **yoked/replayed feedback** condition, and a **temporally shuffled feedback** condition.
- Behavioral primary outcome: does the system's *subsequent action selection* depend on the actual consequences of its earlier action, beyond matched stimulus exposure and action frequencies?
- Instrumental secondaries: event-triggered PCA velocity, TC/DTC/O, MIP partition identity, selective edge plasticity, reafferent latency distribution, and action-to-next-action directed predictability.
- Gate: active-contingent behavior separates from at least the preregistered matched controls, with the effect surviving a held-out initial state or seed. An entropy change alone does not pass.

### P2. Retained adaptation after engram resume

- After measured experience, serialize the **full endogenous causal organism state**, preserving Germ identity and finite-resource internal structure. In a separate resumed run, restore the engram and replay the same controlled test without external replay of prior history.
- Primary outcome: learned action-contingent differences persist on restart and distinguish the experienced organism from a fresh matched baseline.
- Secondary instruments: distributions of participation/hub roles, territory Hellinger distance, MIP state and selective plasticity. Structural refinement is allowed to change allocation while total engram size stays finite or fluctuates.
- Gate: behavioral retention survives restart. Log files, figures, and audit outputs remain external artifacts, not engram payload.

### P3. Sequence-dependent interaction

- Compare ordered event sequences A→B and B→A, with matched exposure counts; also include an order-shuffled control.
- Primary outcome: conditional response and next-action policies differ in ways traceable to the order of sensorimotor contingencies rather than to token co-occurrence or a fixed output selector.
- Instrumental secondaries: changes in Markov microstates, MIP boundary identity, and non-overlapping response windows.
- Gate: sequence matters on held-out probes and the distinction persists in the appropriate continuation branch.

### P4. Cross-era information-regime comparison

- Freeze an identical channel manifest and identical Gaussian TC/DTC/O estimator for a compatible old trace, Aura trace, and current sensorimotor trace, with matched windowing and regularization. Report which channels are absent and do not silently impute them.
- Primary outcome: determine whether the historical positive-O vs. Aura negative-O contrast persists after estimator and channel matching.
- Gate: comparison is **indeterminate** when no common channel set or compatible state semantics can be justified; do not fabricate a developmental conclusion.

## 6. Source-to-instrument data contract

Any new sidecar should require the experiment to declare its sensorimotor channels. No fixed lexical schema, global scan, or hidden model objective. Minimal suggested fields:

- **Endogenous ordering:** `endo_tick` plus an explicit event/subtick ordering field if multiple observations share an update. Keep legacy row-index aliases separate.
- **Exogenous provenance only:** `exo_timestamp_utc` and optionally `exo_time_s`/`exo_dt_s` for observation and performance. Never use exogenous clock continuity as an engram persistence requirement or infer that an observation timestamp drives endogenous phase.
- **Run lineage:** Germ hash, initial and resumed engram hash, seed/configuration fingerprint, branch ID, and source hash in **external experiment records**.
- **Sensorimotor trace:** event IDs for afference, efference, actual world action, subsequent reafference, and the observed outcome; distinguish planned action from executed action and injected feedback.
- **Internal observables:** named sparsity, firing/activity, phase, applicable walker/scout specialty channels, selected territory-level summary, and any explicitly identified reward-like signal; define which are independent measurements vs. mathematical transforms of one another.
- **State snapshots:** a read-only structural summary at locked update intervals; compute MIP/TC/etc. outside the organism and never insert analysis results into its cognition by default.

**Naming separation:** `runtime_phase` (original program output), `entropy_epoch` (offline segmentation), and `endo_tick` (update index) are distinct. The 15040-row legacy trace contains runtime phases `0` and `4`, while E1/E2/E3 are offline entropy-defined epochs. These should not be conflated.

## 7. Current limitation and next executable step

The uploaded sensorimotor experiment index is a path inventory, not the actual current run's trace bytes. It identifies relevant existing experiment families under `Afference-Reafference_Experiments/keyboard/`, `Afference-Reafference_Experiments/intent_translator/`, and `Actuation_Intent_Trace_Experiments/`, but by itself cannot establish which field names or behavioral outcomes those runs contain. The accepted modern working-tree source is likewise not contained in this historical ZIP.

**Next implementation target:** obtain one existing action/efference/reafference trace and the corresponding pre/post engram checkpoints from the accepted working-tree lineage. First run read-only P1 instrumentation against the *existing* trace and its controls. Only after measuring that baseline should we preregister changes to runtime instrumentation or stimulus conditions. This avoids recycling old metrics as proof of a loop that has not closed, while exploiting the instrumentation work already done.

## 8. Scope and status ledger

| Item | Status |
|---|---|
| Historical package inventory/hash audit | **Completed** |
| Historical TC/DTC/O relation and epoch estimates | **Rechecked** |
| 90%-overlap sensitivity through 10 non-overlapping offset views | **Completed; 10/10 preserved direction** |
| Historical derived-tables/figures reproduction | **Completed with reconstructed input packaging** |
| Original raw-trace → TC/DTC/O + MIP estimation reproduction | **Not included in historical script; to recover** |
| Old-vs-Aura common-estimator comparison | **Proposed, not run** |
| Current Mirum action-contingency/retention/sequence experiments | **Proposed, not run** |
| Changes to source code, Germ, or engram format | **None** |

### Historical materials used

- *Integration–Segregation Balance in Zero-Training Cognitive Regimes* (Feb 21, 2026), bundled PDF and tables.
- *Predictive Feature Architectures for Self-Supervised Say-Events* (Feb 19, 2026), pp. 3–5, 14–17.
- *Dynamic Phase-Space Signatures and Principal-Component Shifts Across Cognitive Regimes* (Feb 21, 2026), pp. 1–4.
- *Causal Density Dynamics and Markov Entropy in Artificial Cognition* (Feb 21, 2026), pp. 2–4.
- *Phase Transitions and Metastable Regimes in Real-Time Cognitive Connectomes* (Feb 21, 2026), pp. 3–6.
- *Four Independent Complex-Adaptive Signatures in the VDM Runtime* (Feb 20, 2026), pp. 3–9.
- *Complexity Metric Dashboards for Artificial Consciousness* (Feb 21, 2026), pp. 2–7.
- *Emergent Criticality and Avalanche Scaling in Non-Trained Cognitive Firing Patterns* (Feb 21, 2026), pp. 2–10.
- *Aura Distinction Inventory v0.7* (Mar 16, 2026), especially D2.7, D4.4, D4.6 and later sensorimotor-related distinctions.
