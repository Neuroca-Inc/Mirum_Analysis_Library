# Mirum sensorimotor physiology × learning preregistration (PROPOSAL)

**Status:** DRAFT / AWAITING APPROVAL. No runtime changes or experiment scheduled.

## Claim under test

With the same initial germ-defined organism state and external task budget, an intact action→environment→reafference contingency yields a learned, retained improvement in task-relevant action selection. If a difference exists, quantify whether changes in internal burst organization, topology and regime occupancy accompany it.

**Do not collapse the two claims:** a complexity/criticality change is a *candidate explanatory readout*, not behavioral learning. A behavioral improvement without a change in the chosen criticality metrics is still a valid sensorimotor learning result.

## Prerequisites before freezing preregistration

- Verify an accepted working-tree source/content hash. Use the presently accepted lineage unless a newer authoritative snapshot is supplied.
- Inspect actual `io/`, `sensorimotor/`, efference/afference, scout, and engram save/restore call sites. The September file-tree index is not source code and cannot certify their current behavior.
- Define the native action object, motor-choice event and reafferent observation using source-visible schemas. No inferred `did_say` alias.
- Lock the task's externally observable target and success metric, germ lineage, config, update budget, opportunity count and autonomous action policy. No experiment-specific outcome tuning after viewing results.
- Define controlled branches and independent seeds before running. Avoid unrestricted sweeps until the primary test is measured.

## Contrasts

| Arm | Motor choices | Reafferent feedback | Interpretation |
| --- | --- | --- | --- |
| C: Contingent | Native and autonomous | Real consequence of the chosen action | Hypothesized learnable closed loop |
| Y: Yoked | Native and autonomous | Matched stream generated independently of this organism's choices | Same exposure, broken action→outcome linkage |
| S: Reafference-shuffled | Native and autonomous | Feedback values and counts preserved; verified temporal/action pairing disrupted | Distinguishes timing/contingency sensitivity |
| O: Output-observed baseline (secondary) | Native signals measured without applying actions to environment | Exogenous sensory traffic with matched schedule | Tests consequences of effective actuation; must not be treated as matched for all motor statistics |

If a fixture cannot produce Y/S while maintaining matched sensory content, do not claim a controlled contingency test. Prefer documented unidentifiability over simulated positive feedback.

## Endpoints, in order

1. **Primary behavioral:** predeclared held-out action-choice success conditional on the observed context (accuracy or task reward as defined by the fixture). Use action opportunities as denominator, not clock seconds or emission count.
2. **Primary persistence:** identical held-out behavior after save→stop→reload of the **whole mutable organism state**, with invariant germ identity and bounded replay instrumentation, relative to controls and to pre-learning performance.
3. **Directed coupling:** action-dependent latency and selectivity of reafference, state change and subsequent action. Measure signed event-aligned effects and condition/Y comparisons, with actual externally enforced interventions.
4. **Secondary physiology:** `firing_var` spectral exponent, threshold avalanches (q from historical fixed set), IAAFT-matched controls, burst maximum duration, hub recurrence, territory-mass Hellinger, basin dwell, PCA displacement and integration/segregation. No scalar serves as a surrogate for endpoint #1 or #2.

## Analysis and failure gates

- `endo_tick` monotonically increments once per endogenous update in any analyzed segment; missing rows/NaNs are measured and invalidate a supposedly contiguous window. `exo_timestamp_utc` and `exo_dt_s` are telemetry/provenance only. Independent runs must never be concatenated into one apparent time series.
- Each per-run arm has full validated action/opportunity/reafference records, matched fixtures and a bounded initial-state lineage; behavior compared with independent replicated lineages, not only many correlated updates from one organism.
- Yoked feedback must be demonstrably independent of the current organism's motor choice conditional on the controlled schedule. Verify exact assignment schedule and counterbalancing in external provenance.
- Use fixed predeclared windows/quantiles. Report threshold sensitivity, at least IID shuffles and multiple (not a single) IAAFT surrogates; record their spectral-fidelity error and null-tail sufficiency. Also compare lognormal/stretched-exponential tails before strong power-law model claims.
- Select statistical tests and success thresholds **after** inspecting current fixture semantics and empirical baseline variance but **before** receiving any new outcomes; record them in the ratified preregistration. The historical paper's beta interval is not a universal performance goal.
- Validate that all persisted adaptive state needed for the behavior survives exact save/restore. Provenance/telemetry logs are never reconstructed as if they were the engram.
- A failed, unavailable or nonidentifiable endpoint must be explicitly labeled as such. Do not replace failure with richer plots or latent-state analogies.

## Staged authorization

**Stage A now (completed in companion):** offline replay/instrument control on historical data. No core mutation.

**Stage B on source validation:** adapter-only diagnostic extraction from a bounded accepted Mirum trace, before new experiments.

**Stage C only after approval:** run predeclared C/Y/S comparisons and full-state persistence intervention.

**Stage D if Stage C supports it:** walker/neuron and nine-scout population allocation study, controlling overall walker count, hop depth and motor opportunity budget independently.
