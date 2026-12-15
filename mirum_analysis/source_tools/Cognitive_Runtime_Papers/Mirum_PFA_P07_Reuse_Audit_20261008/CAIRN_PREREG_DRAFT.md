# CAIRN PROPOSAL DRAFT: P07 -> Native Preparation, Consequence and Retention

**Status:** DRAFT ONLY / NOT APPROVED / NOT EXECUTED  
**Provenance basis:** Predictive Feature Architectures source package, read-only review 2026-10-08.  
**Source lock:** accepted `a308fd9fb258afb6d66705e335659fd3edd1e6c3c8878945eb92caf919eee1dc` lineage unless replaced by a newer explicitly accepted snapshot. Actual source and available event schema must be checked before any executable preregistration is ratified.

## Question

Can native Mirum action preparation and action-contingent reafference generate measurable, subsequently retained improvements in action selection that are not attributable to release-gate timing, input amount, deterministic decoder authorship, externally imposed optimization, or repeated exposure alone?

## Four distinct endpoints

1. **Timing**: pre-release event-local state predicts the upcoming gate crossing at positive `endo_tick` leads (historical PFA is the same-tick reference, not success criteria).
2. **Selection**: before release, native efferent state distinguishes the selected opaque operation/lane from alternatives. Candidate selection, physical witness and outcomes are separately observed.
3. **Consequences**: after a witnessed actuation, the next chosen action or sequence changes conditional on actual reafference, beyond matched noncontingent feedback.
4. **Retention**: improved outcome or action selection persists after a feedback-free interval, and after full causal-organism Engram round-trip against a matched freshly germinated/baseline continuation.

## Experimental arms (requires approval)

A. Native motor/reafference closed-loop, consequence contingent on organism action.  
B. Yoked matched feedback: same sensory payload counts, order distribution and intensity but detached from this organism's chosen actions.  
C. Native action with sensory occlusion or temporally shuffled feedback as negative control, using already accepted ports.  
D. Continued A and B after a feedback-free interval and verified complete-Engram reload; baseline/Germ comparisons preserved.

All externally administered tasks and outcome measurement remain outside Mirum. No internal reward/optimizer based on task answers is added. Dynamic motor state, map, scout, RNG, sensory and actuator state reside in the complete entity; experiment logs/reports and scoring do not.

## Dataset to lock before execution

- Accepted source tree identifier and SHA-256, Germ hash and immutable genome; event schema version, config and complete-Engram validator.
- Native pre-release candidate trace; endogenous state summary; `b1_z` and release reason; output witness; real reafference witness; post-feedback state and future choices.
- Identity and action/feedback pairing IDs; independent observer coordinate `exo_timestamp_utc`; `endo_tick` as update ordering. `exo_time_s` is telemetry only unless explicitly differentiated from causal model coordinates.
- Bounded instrumentation and sparse checkpoint readers, no runtime global scans.

## Controls and analysis safeguards

- Do not use same-tick B1 as a prospective preparation measure; measure leads > 0 and release-independent motor-preparation traces.
- Exclude B1 and direct output variables from the independent macrostate segmentation; then measure whether B1 spikes are enriched at transitions.
- Match or stratify on phase, afferent quantity, input history and exposure, and preserve within-organism causal order in the real condition.
- Use chronological holdout; fit all standardization, PCA, language or feature transforms on training periods only; paired seed/source controls. Event-aligned analyses must include shifted-yoke and event-time permutation nulls.
- Define and preregister sufficient sample size, effects, uncertainty intervals, multiple-testing rule, and objective external outcome scoring before the new run. No post-hoc threshold changes.

## Preregistration success/failure topology

- Gate-ready but no distinct native action selection: **timing-only** result.
- Native selection but no outcome-contingent difference: **selection without demonstrated learning**.
- Outcome-contingent correction without persistence: **short-lived adaptive response**.
- Correction sustained across no-feedback interval but lost on Engram reload: **retention/reconstitution discrepancy**.
- Corrective choice and external outcomes preserved through the complete-Engram continuation, outperforming yoked/matched controls on held-out trials: **evidence of retained native action-contingent learning**.

No state of this draft implies subjective awareness. It concerns measurable organism behavior and its endogenous causal substrate.

## Release conditions

Researcher approval required before modifying source, fixtures, active organism state, or running new experiments. Preserve all existing source, runtime processes and experiment artifacts. Required first action is read-only schema audit of accepted runtime plus the historical aperture lag/control and keyboard witness results named by the filesystem index.
