# What the library reproduced

The recording in [the full report](../evidence/rc1/report.html) is the reference supplied with Mirum v0.6.0-rc.1. The other calibration source is the 229,106,685-byte Mirum Analysis Tools archive. Identifiers and digests are in [the continuation record](../CONTINUATION.md). Results below refer to these versions.

## 1. Trace one physical recording across independent records

The launcher stopped at the boundary after 900 updates and continued for 100. There are 1,000 observed tick records and 998 elapsed intervals within the two sessions. The restart is excluded from the duration statistic. All 1,000 SIE gate values agreed within 10⁻⁷ with the clamped maximum of runtime valence and cached SIE v2 valence.

The [cross-stream table](../evidence/rc1/tables/crosscheck/comparisons.csv) contains 21 checks with zero disagreements. The first comparison uses overlapping scalar and pulse fields. The second uses the motor record. The last reconciles the ten saved topologies at their completed tick.

| Observation | Witness |
|---|---|
| Firings | 10,843 scalar pulse spikes and 10,843 recorded membrane firings across 988 cells |
| Launches | 97,587 launches, exactly nine per firing |
| Traversal | 365,373 visits, with ADC and SIE cursors in agreement |
| Change records | 10,601 time-constant changes and 10,824 threshold changes |
| Motor and return | 85 native releases, 30 nonempty outputs, 30 keystrokes and 30 reafference completions |
| Receptor traffic | 795 applications, including 765 somatosensory and 30 reafferent. The reference declares external text false |
| Graph at update 100 | 21,040 directed entries, 10,520 reciprocal pairs and 10,520 recorded active synapses at completed tick 99 |
| Graph at update 1,000 | 15,268 directed entries, 7,634 reciprocal pairs and 7,634 recorded active synapses at tick 999 |

The raw pulse hash and counts also matched the release's own `evidence/merged/run.json`. The [all-cell checkpoint report](../evidence/response/report.html) includes the twelve cells outside the firing subset. At gap 24 the equal-pulse drive needed to fire from rest fell for 675 cells, rose for 313 and stayed fixed for 12. The median absolute change across 1,000 cells was 0.3616202%. This readout freezes the saved parameters and tests response from rest. The trajectory-level experiment for retained behavior needs a separate control.

## 2. Recover an intervention from independent arms

[The stock comparison](../evidence/withdrawal/report.html) uses the 14 numeric fields packaged in the example. The same-seed original and repeat agreed over all 1,000 updates. Withdrawal first appeared at tick 100. Visited-node count, coverage and entropy first differed at 101. The runtime valence and TD signal first differed at 102. The cached SIE v2 valence, SIE gate and active edge count remained equal across these arms. This witness separates changed visitation from changed topology or changed gate output. Trace the historical scout intervention and the newer membrane recording as different producers.

## 3. Correct a historical information measure

The Aura script `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/run_consciousness_suite_aura.py` used a determinant ratio in dual total correlation (DTC). In the Gaussian expression the joint log-determinant term was missing. In nats, use

```text
TC  = 0.5 × (sum_i log Σ_ii − log det Σ)
DTC = 0.5 × (log det Σ + sum_i log (Σ⁻¹)_ii)
O   = TC − DTC
```

The independent implementation recomputes DTC as joint entropy minus the sum of conditional entropies using QR and conditional residuals. The primary estimate uses the correlation matrix, a rank check and conversion to bits. The correction is reproducible in [the estimator replay](../evidence/information_replay.json) and [independent audit](../evidence/independent_information.json).

**Unit check.** In window 9343–9492, changing only the complexity unit by a factor of 1,000 changed the archived O from −26.238869 to −19.331114 nats. Restoring only the missing term at the original regularization gave +1.469097 nats in the original units. The current unregularized estimate yielded +2.698953 bits in both unit systems. This separates the formula repair from changes in units and treatment of rank.

| Same archive | Eligible windows | Positive | Negative |
|---|---:|---:|---:|
| Archived expression, reproduced | 766 | 0 | 766 |
| Missing term restored at original regularization, restricted to shared support | 502 | 385 | 117 |
| Corrected nine-variable estimate, no ridge | 502 | 334 | 168 |
| Sensitivity check using eight variables throughout, excluding log_text_words | 736 | 317 | 419 |

Thirty windows crossed missing ticks. In 234 more, `log_text_words` was constant. Of those additional 234 windows, 232 gave a negative value for the eight-variable panel. The original uniform-negative result depends on a formula error. The positive fraction among the 502 eligible windows also depends on selection. Report panel, coverage and estimator with any sign count. These overlapping windows are descriptive, with no independent-sample interpretation. The original source and data remain intact.

## 4. Other calibration evidence

| Route | Executed check |
|---|---|
| Transfer entropy | 264 historical directed lag results reproduced across 68,403 ticks. Identical triple counts and maximum absolute discrepancy 2.78 × 10⁻¹⁶ bits |
| Clock | On 1,531 Aura measurements, the published 49.983996799 s fit reproduced R² = 0.77813139. The corresponding 25.90818-tick fit gave R² = 0.09629778. The rc.1 windows have mixed signs for the difference between wall and tick fits |
| Dynamics | Eight archived avalanche counts and eight spectral slopes recovered. All eight structural transition ticks recovered. 1,200 historical lag recurrence rates matched on two contiguous Aura epochs |
| Boundaries | The [legacy Aura report](../evidence/aura/report.html) includes 97,229 records in the archived rotations plus 851 from the active tail. All 98,080 match the parallel loose-log route, including 530 historical say events |
| Structure | Ten current, five historical HDF5 and two detached NPZ inputs exercised. Four Aura edge Jaccard and territory stability comparisons reproduced. Linux libhdf5 1.14.5 handled HDF5 here. The optional h5py route needs a separate platform test |
| Historical tools | Five original command-line instruments ran, six original criticality checks passed, and H and F matched all 28,993 supported rows of a 29,177-row table. See [commands and evidence](original-runs.md) |

## 5. Packaging checks

All 80 tests passed with the two original source trees available. The same suite passed from the wheel in a fresh environment using the installed scientific dependencies. The independent information audit added two checks. Original-source restoration reconstructed 680 files and verified every hash, including 30 dashboard manifest entries. The offline UI logic was exercised with an in-memory JavaScript harness, covering catalog filters, 8 recipe choices and 24 signal selectors. A graphical browser was unavailable for a visual layout check. See [reproduction](reproduce.md).
