# SMA01: Native action-contingent acquisition and retention

**Status:** Proposed, not approved and not executed.  
**Measurement provenance:** Current accepted runtime source hash must be locked before running. Historical phase-space ZIP is an instrument reference, not the experiment subject.

## Central claim to test

From an identical state of the same Mirum organism, allowing the *organism's own selected motor acts* to produce differentiable environmental consequences should yield state-conditional action selection that improves over exposure to equivalent noncontingent sensory outcomes; the resulting change should persist across entity-only engram continuation without incorporating experiment logs.

This is **not** an exercise in getting keyboard characters emitted. Emission count is only a diagnostic. Successful native learning requires contingent choice, environmental consequence discrimination, and retained adaptation.

## Controlled arms and constraints

1. **Contingent:** Actual motor selection determines world transition and delivered reafferent input.
2. **Yoked replay:** A sibling initialized from the same immutable Germ and precisely copied experimental starting engram receives matched sensory/consequence histories that are not caused by its own selected action.
3. **Sequence-disrupted control:** Preserve stimulus identity/frequency marginals while disrupting temporal action/reafference alignment. An independent shuffle randomization seed is fixed in the prereg.
4. **Rule-reversal challenge:** Change the action-to-consequence relationship after an acquisition period; observe adaptation and whether earlier policy is selectively overridden, not merely overwritten by logging.
5. **Persistence:** Save the entire *actual organism* as an engram, stop the runtime, resume using only whole-entity persistent state plus immutable Germ, and repeat an otherwise matched no-feedback probe. External clocks and experiment logs are not required for memory persistence.

Fix episode structure, number of available motor actions, feedback schedules, seeds, pauses, target mapping, measurement horizons, and quantitative success criteria **before** experimental execution. Numeric thresholds must be established from independent baseline/power studies and cannot be tuned using the positive outcome.

## Primary outcomes

- Heldout `P(correct action | world state, history)` or contingency prediction on trial configurations that were not used to define a target mapping.
- Difference in contingent-minus-yoked world-state improvement and action specificity, with uncertainty and independent-seed replication.
- Retained action specificity measured after engram-only resumption, compared with preregistered pre-acquisition baseline and yoked control.
- Correct direction of adaptation after contingency reversal without destroying earlier provenance.

## Secondary / mechanistic outputs

- Action-conditioned latent state transition and event-locked motor-gate signature, measured on a **newly fitted, training-only** state projection rather than assuming historical PC3 is universal.
- State-space occupancy, Markov slow-mode spectrum, spectral recurrence, bounded-window TC/O/MIP, and sparse connectome/ADC change.
- Independent outcome attribution: action ID, world transition ID, reafferent frame, post-feedback state update, and later selected action linked by endogenous update sequence.
- Domain-specific scout activity stratified by the current nine roles; walker-neuron ratio, resource usage, and runtime execution profile logged as configuration variables.

## Failure conditions / disqualifying shortcuts

- World interaction occurs but action identity does not affect consequences, or the observed improvement disappears in heldout contingency trials.
- Shuffled/yoked controls match the contingent arm under the frozen primary outcome.
- A decoder, replay artifact, embedded answer key, or external scripted policy supplies the reported correct action instead of current intrinsic selection.
- The effect vanishes under engram-only continuation, or requires replaying logs as memory.
- A temporal effect comes only from observation timestamps or externally defined elapsed seconds rather than demonstrated internal causal updates.
- Analysis requires a full organism/global history scan on each update, or assumes earlier `vt_walkers` maps unchanged to modern `ScoutPopulation` semantics.

## Implementation gate

Do not modify active state or issue experiment-driving instructions until the authoritative current source has been inspected for actual afference, efference, reafference, selector, world fixture, Germ, and engram interfaces. Lock one source snapshot, one proposal, one baseline, and one preregistered intervention before initiating trial branches. Instrument externally with bounded traces and preserve the exact whole-organism state.
