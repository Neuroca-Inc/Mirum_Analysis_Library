# Mirum: Predictive Feature Architectures, archival reanalysis and reuse map

**Review date:** 2026-10-08  
**Status:** archival package inspection and read-only reanalysis complete; future runtime studies are proposals only.  
**Input:** `Predictive_Feature_Architectures_Lietz(1).zip`  
**Original paper:** *Predictive Feature Architectures for Self-Supervised Say-Events* (Lietz, February 19, 2026).  
**Scope:** Pre-locality 1,000-node archived VDM Runtime segment, not the modern accepted Mirum sensorimotor source.

## 1. What the package establishes

The paper's central distinction is **release timing versus emitted content**. It predicts `did_say` from telemetry measured at the *same* runtime update tick; it does not measure correctness of the emitted content, chosen opaque motor operation, embodied task success, or retained sensorimotor competence.

- Source run: `runs/original_1kN_20250811_234347`, resumed from `state_316740.h5`; reported header rate 10 Hz. Historic `t` indexes are **`endo_tick`** in current nomenclature, not an internal physical clock.
- Data: 68,403 consecutive ticks, original indices 316741 through 385143, 312 `did_say` events, 60 `b1_spike` events.
- Published same-tick seven-feature classifier: holdout ROC AUC = 0.999393; AP = 0.859977. Both reproduced exactly to floating-point tolerance using the bundled 31-column tick table.
- `b1_z` dominates the readout; `vt_coverage`, connectome entropy, active-edge count, recent-input flag, input flag and phase are auxiliary. The published topic ablation shows near-identical gate discrimination with and without text-derived topic features. *This supports separability of observed actuation timing from content but does not establish useful native action selection.*
- The paper also describes 60 microstates coarse-grained to 4 macrostates and transition-associated release. Transition/event counts reproduce from the archived table.

### Recomputed actuation event rates

| Condition | Ticks | Say ticks | Conditional say rate |
|---|---:|---:|---:|
| no `b1_spike`, no input | 32,714 | 215 | 0.006572 |
| no `b1_spike`, input | 35,629 | 53 | 0.001488 |
| `b1_spike`, no input | 32 | 16 | 0.500000 |
| `b1_spike`, input | 28 | 28 | 1.000000 |

The occurrence of a B1 spike is **not equivalent** to occurrence of a say-event: 44 of 312 say-events coincide with the 60 spikes at the paper's threshold. B1's *continuous* level is substantially more informative than the very high binary spike cutoff.

## 2. New archival measurement: past state versus same-tick release

The original classifier used features at the same `endo_tick` as the action label. The new read-only analysis evaluates those same features against future labels at lead 1, 2, 3, 5, 10, 20 and 50 endogenous update ticks. Each classifier uses the original chronological 70/30 test design. The labels are never used to construct a runtime controller.

| Lead in `endo_tick` | All-seven ROC AUC | All-seven AP | `b1_z` only AP | Without `b1_z` AP |
|---:|---:|---:|---:|---:|
| 0 | 0.99939 | 0.85998 | 0.95079 | 0.04833 |
| 1 | 0.78570 | 0.01492 | 0.00257 | 0.00517 |
| 2 | 0.48496 | 0.00530 | 0.00414 | 0.00550 |
| 3 | 0.48002 | 0.00520 | 0.00424 | 0.00616 |
| 5 | 0.52413 | 0.00491 | 0.00491 | 0.00504 |
| 10 | 0.52977 | 0.00513 | 0.00476 | 0.00518 |
| 20 | 0.49938 | 0.00538 | 0.00423 | 0.00548 |
| 50 | 0.50168 | 0.00465 | 0.00518 | 0.00463 |

Holdout label prevalence at lead 0 is 0.004629. With shuffled training and test labels, the same seven-feature classifier has ROC AUC 0.514802 and AP 0.004990.

**Interpretation:** the existing telemetry is an excellent readout of a released output, with limited prospective predictive precision one tick before and near-prevalence precision by two ticks. This result does not imply that *all* pre-action preparation is absent; the original log contains scalar projections but not native competing motor preparations and localized pre-release efferent trajectories. The observed mean `b1_z` around the 312 historical say ticks is approximately −1.077 at lead −1, +2.332 at release, and −1.151 one tick afterward: a sharp boundary pulse rather than a long positive precursor.

**Scientific application:** carry the *separation of actuation opportunity from selection and consequence* into the modern protocol. Do not transplant a trained logistic diagnostic into the zero-training organism or use near-perfect same-tick AUC as evidence for prospective decision competence.

## 3. Macrostate transition finding and necessary independent control

Of 68,403 ticks, 342 have macrostate transitions; these include 11 say-events and 13 B1 spikes. Hence transition-associated rates are 7.052 times the global say-event rate and 43.335 times the global B1-spike rate.

However, the source's microstate PCA includes `b1_z`, then clusters that state. It is **not independent evidence** when that clustering places B1 spikes near inferred transition boundaries. An independent test should reconstruct coarse states *without* `b1_z` or any directly derived release indicator, freeze that segmentation, and only then measure release enrichment. This isolates genuine multichannel state transitions from a partially self-referential boundary detector. The original result remains a valid descriptive joint-state measurement.

## 4. Cross-paper instrument dependency map

The supplied cognitive-runtime papers furnish complementary **measurement instruments**, not interchangeable claims about cognition:

| Historical work | Reusable instrument | Modern sensorimotor question |
|---|---|---|
| Predictive Feature Architectures | B1 timing aperture, time-split ablation, event-triggered state windows | When is action released; does preparation precede release? |
| Dynamic Phase-Space/PCA Regimes | state-space velocity, participation ratio, microstate residence | Does a chosen native action emerge from a distinct *pre-release* trajectory rather than an output spike? |
| Phase Transitions/Metastable Connectomes | snapshot edge count, out-degree Gini, structural basin dwell | Does feedback contingency induce a different structural trajectory from an equally stimulated yoked control? |
| Causal Density and Markov Entropy | conditional directed predictability and transition entropy | Are motor choice and reafferent consequence coupled over causal lags beyond shared phase and input effects? |
| Integration–Segregation Balance | TC, DTC, O-information, MIP identity | Does native sensorimotor action integrate with reafference while keeping distinct preparations differentiated? |
| Complexity Metric Dashboards | multi-observable read-only regime monitor | Is the organism active, saturating, shifting, or collapsing? This is monitoring, not a task-success score. |
| Emergent Criticality and Avalanche Scaling | PSD slopes, avalanche durations and distributions, null surrogates | Does adaptive sensorimotor work preserve or change multiscale physiology? Not itself proof of learning. |
| Four Complex-Adaptive Signatures | long-lag hub recurrence, two-basin structure, ADC distributional distance | Can structural motifs recur under changing role assignments while behavioral adaptation is retained? |

**Dataset separation:** numerical values across the historical 1k runs and the later 5k Aura run belong to different organisms, configurations, telemetry slices and/or estimators. Transfer the *methods* subject to schema validation, not their numeric thresholds or unearned mechanisms.

## 5. Mapping onto accepted modern VDM Runtime / Mirum

The accepted modern sensorimotor chain is: native afference -> endogenous VDM state -> opaque operation/lane preparation -> release aperture -> articulation/physical keyboard witness -> actual reafference -> later state correction. The accepted `a308fd9f...` source lineage is **not supplied inside this paper package**, so this review makes no claim of having inspected or modified its current code.

Distinguish four evidence classes:

1. **Release timing**: Was the boundary/aperture open? Historical PFA provides a strong same-tick instrument.
2. **Native action preparation and selection**: Which competing opaque operation/lane was actually prepared and selected *before* release, and how did the alternatives evolve? Requires native efferent and preparation traces missing from the old scalar package.
3. **Action-contingent learning**: Does a physical witness/reafferent consequence change later choices in a way that survives a matched noncontingent-feedback control? Requires matched, properly intervened closed-loop experiments, not just association in telemetry.
4. **Retention / sequencing**: Is the changed behavior preserved across feedback-free intervals and a full-entity Engram save/resume, and does it support multi-action sequences? Requires the *entire causal organism state* with immutable Germ; logs, scored outcomes, prior text, and external reports must stay outside the Engram.

**Read-only witness contract (experimental trace, not organism memory):** pre-release `endo_tick`, opaque preparation identifiers, candidate availability, aperture/readout, selected opaque operation/lane, physical actuation witness, actual raw-output reafference, and subsequent endogenous state differences. Carry absolute UTC provenance as `exo_timestamp_utc`; external elapsed seconds, when available, are observation coordinates and not an endogenous causal clock. No new fixed optimizer/selector, vocabulary decoder, curriculum or answer key may be smuggled into VDM.

The analysis should be event-local or computed offline from already-produced sparse checkpoints. Do not add global graph scans to the live update loop. Retain existing process and persistent state unless evidence justifies intervention.

## 6. Existing experiments to retrieve **before** designing more runs

The supplied filesystem index contains the following artifact paths; it establishes *names and locations only*, not correctness or empirical findings in their contents.

- `Efference_Experiments/vdm_aperture_control_comparison_clean/reports/RESULTS.md` and its closed-loop, passive, replay, and shifted aperture traces.
- `Efference_Experiments/vdm_aperture_lag_ladder/reports/RESULTS.md` plus recorded leading, shifted, and matched-random aperture variants.
- `Afference-Reafference_Experiments/keyboard/vdm_keyboard_intent_trace_v8_full_neural_telemetry/analysis/summary.json`, keyboard presses and executed analysis notebook.

These are the most direct historical counterparts to the package's gating and pre-release questions. Their full contents were not included in the present ZIP, so they are pending read-only comparison, not material on which to claim new empirical results.

## 7. Provenance and reproducibility audit

- ZIP CRC integrity: PASS.
- Package-level `PROVENANCE_manifest.json`: 36/36 listed file SHA-256 hashes and byte sizes match.
- Historical table: exactly 68,403 contiguous tick records, 31 fields, only `macro_prev` has a single boundary null.
- Original ROC AUC/AP: exact reproduction using the archived feature list and a rederived trailing-window input flag. No raw source code is run.
- The PDF's provenance card prints tick-table SHA-256 prefix `713df6b98d4d40fc...`; the bundled table manifest and actual table hash begin `b0585c82d6b1e076...`. This mismatch is a *source identity question* to reconcile before claiming bit-identical regeneration from the historical version. The current ZIP is internally consistent.
- The historical `scripts/run_all.py` expects an upstream `utd_events.jsonl` ZIP via `--input_zip`; that raw archive is not in this package. Consequently source-to-figure re-execution cannot be claimed from this ZIP alone, although the included prepared table supports the independent analyses reported here.
- The script's input-topic coupling path evaluates future **PC levels** (`Y = PC[h:]`), whereas the paper characterizes a representative output as predicting a **PC difference**. Do not silently equate these targets; re-evaluate the raw input-topic effect against precisely defined prospective state-change targets if it is needed downstream.
- `tfidf.fit_transform` and text SVD are fit on the complete sequence before temporal train/test regression. Future out-of-sample topic predictions should fit topic transforms only on training periods.

These last points constrain transport of *methods*, not the verified historical release-timing association.

## 8. Practical next action

**Do not start by rewriting the Mirum motor interface.** First use the already named aperture lag/control and keyboard witness archives, if made available, to construct a *read-only event schema alignment* and identify which modern traces already contain competing motor preparations and post-consequence changes.

Then draft and ratify a Cairn preregistration for a **matched contingent-versus-yoked feedback trial**: one experiment with the actual native efference/reafference path, another with matched sensory payloads but broken action-outcome contingency. Hold the source, Germ, workload, ports, observation cadence and base state constant, and measure objective improvement in later action selection and behavior after a feedback-free interval. Add a verified complete-Engram continuation arm to distinguish short-lived change from retained adaptation. Success criteria and exact control match must be locked before running.

The attached `CAIRN_PREREG_DRAFT.md` turns this into a proposal; it has **not** been approved or executed. This analysis package did not alter any organism, runtime, Engram, Germ or external experiment process.

## 9. Deliverables

- `analyze_gate.py`: reproducible read-only source-ZIP analysis; does not execute untrusted source package code.
- `results/prospective_gate_lag_ablation.csv`: all lead-horizon AUC/AP tests, including B1 ablation and held-out prevalence.
- `results/say_event_aligned_profile.csv`: B1, edge and visitation traces around historical output events.
- `results/spike_input_event_table.csv`: verified binary gate/input cross-tab.
- `results/checks.json`: archive/table hashes, manifest status, exact published-score reproduction, shuffled-label control, macrostate enrichment.
- `CAIRN_PREREG_DRAFT.md`: not-approved hypothesis/control/data-contract proposal.

To reproduce (no change to runtime):

```bash
python analyze_gate.py \
  --archive /path/to/Predictive_Feature_Architectures_Lietz.zip \
  --out ./results
```
