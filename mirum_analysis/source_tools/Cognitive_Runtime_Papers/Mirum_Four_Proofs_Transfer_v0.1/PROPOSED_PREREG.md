# MIRUM-SM-FP01: Causal Sensorimotor Learning + Four-Signature Reuse

**Status:** Proposal only. Requires explicit user approval and verification of the authoritative current source and actual experiment code/trace schema before running or modifying anything. **No intervention authorized by this document.**

## Research question

When an individual Mirum experiences a controllable action-to-sensory-consequence contingency, does its **subsequent action choice and retained behavior** change because of that contingency, rather than input exposure alone, chance motor emissions, externally supplied reward scripts, or uncontrolled structural growth? Can the historical four-signature instruments explain the observed endogenous remodeling without being mistaken for the primary learning result?

## Fixed starting conditions

- Bind all runs to a single verified authoritative VDM RT commit/snapshot, config, Germ digest, and initial engram. Record all relevant source and input hashes.
- Preserve the organism's actual endogenous causal state; never require exogenous wall-clock continuity as an engram persistence condition.
- Verify ownership and distribution of the **one total scout/walker population** among nine persistent specializations if the current authoritative source is the accepted a308 lineage. Do not introduce old connectome-owned walkers by importing historical code.
- Keep all intervention logic in the external fixture; diagnostics are read-only. No hardcoded semantic labels or artificial “correct answer” inside the organism.
- Use sparse-local instrumentation and bounded readout costs. No global full-connectome scan in the per-tick runtime path.

## Controlled experimental lanes

| Lane | Sensory consequence | Why needed |
|---|---|---|
| Contingent | Consequence depends reproducibly on action actually executed | Tests action-outcome learning |
| Yoked/uncontingent | Same sensory outcomes and counts, but decoupled from own action | Isolates contingency from exposure and temporal structure |
| Shuffled mapping | Action-to-outcome pairing permuted across trials | Tests specificity, not global arousal |
| Frozen adaptation | Same input/outcome schedule with adaptive state changes disabled by existing supported mechanism | Tests necessity of plasticity, without adding a new learning rule |
| Rest/reinstatement | Pause/reload the actual engram, preserve Germ, then restore the original mapping | Tests retention through state persistence |
| Reversal | Change which action yields which sensory consequence after acquisition | Tests flexibility and relearning, not merely fixed reflex activation |

Only run lanes supported by the current implementation. A lane that would require inventing a new controller or bypassing the actual motor pathway must be flagged as unavailable, not faked.

## Observation contract

Every event must have: run/organism/Germ identity, state/checkpoint digest, `endo_tick`, within-tick event order, fixture condition, candidate actions if observable, selected command, actual motor execution/acknowledgment, afferent frame identifier, reafferent consequence identifier, and explicit action-to-consequence pairing. Use `exo_timestamp_utc` and `exo_dt_s` only as provenance/performance telemetry. The sensorimotor sequence must be reconstructable from actually produced events. The engram contains organism state, not diagnostic logs.

If current code cannot expose one of these measurements, identify the exact missing bridge in a source audit before proposing a patch. Do not substitute textual “say” events for verified external motor execution.

## Primary analysis, predefined before runs

**Behavioral primary:** out-of-sample action-consequence discrimination and repeated correct, action-contingent actuation under matched opportunities, with comparison to no-contingency controls. Use the actual fixture's success definition, specified before trials. Measure first-block vs late-block behavior, reversal response, and post-reload retention without resetting the learnable organism state. Report sequence-level confidence intervals, not tick-wise p-values treating highly dependent samples as independent.

**P1 secondary:** context-conditioned top-K hub recurrence and structural neighborhood/weight reinstatement at a fixed/scale-normalized K, specifically after context disappears and reappears. Nulls include mismatched contexts and within-regime lag-matched pairs. Persistent neuron identity after engram reload is a prerequisite.

**P2 secondary:** PSD and avalanche statistics per endogenous tick over equivalent trials/windows. Report fit bands, threshold sweeps, observed burst counts, surrogate controls, and endo-tick cost. Historical 10-Hz settings are not silently applied to modern timing.

**P3 secondary:** standard out-degree Gini, edges-per-node, occupancy, dwell times, and transition-response associations, stratified by externally matched input and by action/consequence. Do not use historical min-shifted Gini without a separate, explicitly labeled channel.

**P4 secondary:** both normalized Hellinger distance and absolute structural turnover, total territory mass, and resource budget. Compare stabilization/retention within equal-resource budgets and do not equate a declining ratio with fewer absolute changes.

**Companion secondary:** PCA displacement and participation ratio around real actions; MIP/synergy metrics on fixed, documented observable sets; Granger/conditional predictability from earlier cognition papers. These do not replace action-contingent behavioral success.

## Gates to lock before execution

1. **Provenance integrity:** exact source, config, fixture, engram, Germ and instrument hashes; no hidden code drift.
2. **Execution authenticity:** requested, selected, issued, and physically observed action distinguished in records; efference and reafference paired by evidence, not proximity alone.
3. **Causal separation:** contingent lane exceeds yoked/shuffled/frozen baselines on preregistered outcome with trial/block-level dependence accounted for. Specify numerical decision threshold and sample-size/power plan *before* running.
4. **Retention:** positive result survives pause/reload and an independent holdout, with preserved organism-state identity and no access to training telemetry.
5. **Bounded adaptation:** state survives while resource accounting is explicit; no requirement for monotonic memory-file growth or blanket structural stillness.
6. **Meter validity:** every P1–P4 statistic has a published definition, negative controls and fixed window/normalization plan. P4 records both absolute and normalized changes.
7. **No-regression:** compare required existing motor/sensor fixtures and source-level invariants before touching active code.

## Success versus failure semantics

A test can show strong metastability and avalanche scaling while **failing action learning**. Conversely, a competent motor learner may not reproduce the historical exact beta, Gini, or Hellinger values. Report both without conflation. A positive learning claim requires the action-contingent and retention endpoints. A signature-only positive is still a valuable dynamical result, but not a closed sensorimotor frontier.

## Approval boundary

**Prepared for review, not executed.** Before running, confirm the live source snapshot, existing event schema, supported fixture, chosen sample sizes, and numeric gates. Then approve the design as a distinct preregistered experiment. Historical package inspection and script verification above do not alter the accepted runtime lineage.
