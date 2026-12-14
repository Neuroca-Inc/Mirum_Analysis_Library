# Lagged prediction and joint information

Use **flow** to ask whether a measurement adds predictive information about another measurement at a later tick. A second readout measures the joint dependence of a specified set of simultaneous channels. Neither readout proves intervention causality, action retention or learning.

## Start with a question

For example, does the recorded VDM reward scalar help predict next-tick coverage beyond coverage's own last value? Use one run and name the actual columns. In a source checkout, the following command works with the original ZIP and writes to a fresh output directory.

```sh
python -m mirum_analysis run Mirum_Analysis_Tools-20261213-185642.zip \
  --member Analysis_Tools/vdm_data_analysis/bundles/vdm_leadtime_macrogoal_te_v1/inputs/tick_table_1k.csv.gz \
  --only flow --signals sie_v2_reward_mean,vt_coverage -o reward_coverage
```

For current Mirum, use a single telemetry stream or one experimental arm. Examine the producer definitions before treating a channel as comparable to a historical measure. The Python entry point supports separate choices of lags, cadence, bins, channels and null budget.

```python
from mirum_analysis.ingest import read_ticks
from mirum_analysis.flow import analyze

rows = read_ticks("ticks.csv", arm="original")
result = analyze(rows, columns=["sie_gate", "vt_entropy", "vt_coverage"],
                 sample_step=1, lags=(1, 2, 4, 8), null_draws=499, seed=7)
for pair in result["tables"]["flow_pairs"]:
    print(pair["source"], pair["target"], pair["lag_ticks"],
          pair["te_bits"], pair["excess_bits"], pair["p_holm"])
```

A raw measurement table must have a strictly increasing integer `tick`. Split arms, resolve replay overlap at the source and use a known sampling stride. With `sample_step=5`, a lag of 2 samples means 10 ticks. Missing fields, nonfinite values and any interval unequal to the specified cadence break pairwise segments. No interpolation occurs. The source and target both need at least 64 overlapping usable observations, in stretches of at least the larger of 16 samples and twice the maximum lag. These are budgeting and support rules. They give no statistical guarantee.

Automatic selection retains at most five usable, varying columns. It prioritizes historical and current telemetry names, then considers remaining names alphabetically. It skips known metadata and entirely affine copies over the same finite support, such as coverage and unique visits at a fixed population. Use `columns` to examine 2–8 exact fields, including physically distinct measurements that may coincide in one run. Reselect explicitly if an identifier or derived measurement appears among the automatic choices.

## Read the tables

| Table | Meaning |
| --- | --- |
| `flow_channels` | Fields considered, eligibility, usable samples and skipped affine copies. A field beyond the automatic limit has unevaluated counts. |
| `flow_lags` | Every directed pair at each requested lag. Positive lag means source precedes target. `r` is the ordinary unconditioned Pearson coefficient on the same aligned samples. |
| `flow_pairs` | Highest raw transfer entropy per direction, ties resolved to the shortest lag. Includes the lag search control, family adjustment and a separate lag-five projection. |
| `flow_joint` | Simultaneous Gaussian dependence across all selected fields, using all complete rows. It can mix regimes. |
| `flow_windows` | Same dependence on individual time windows, retaining exact ticks and reasons for unavailable estimates. Default width 150, stride 10. Long series increase stride to cap the table at 2,000 windows. |

### Lag sweep and controls

For lag $d \ge 1$ in samples, the estimator computes the empirical conditional mutual information

$$
T_{X \to Y}(d)=I(X_{t-d};Y_t \mid Y_{t-1})
$$

in **bits**. It pools eligible triples across segments while forbidding cross-boundary triples. The default bin count is $\lfloor (N/8)^{1/3} \rfloor$, clamped to 2–8 for $N$ eligible samples. Quantile cut points are computed once per pair, and duplicates collapse. Small categorical alphabets up to the requested bin count keep each symbol, including rare binary events. The rows report the actual bin counts. Explicit `bins` overrides the adaptive rule for matched comparisons. Sparse tables can have large plug-in bias.

Each null replicate circularly rotates the source independently within eligible segments and repeats the entire lag sweep. This preserves source values and cyclic autocorrelation. One segment uses up to 499 distinct nonidentity offsets by default. Multiple segments sample a uniform rotation vector with replacement, including possible zero offsets. Source and target names seed reproducible independent random streams. These comparisons assume exchangeability under rotation. Strong drift and synchronous regime changes can violate that assumption. Use matched intervals, control arms and replications.

- `null_mean_bits` is the rotation mean at the same lag. `excess_bits` subtracts it from the observed value and can be negative.
- `p_shift` is the one-sided exceedance fraction at one lag, with one added to numerator and denominator. `p_maxlag` compares against each rotation's maximum over the entire lag grid.
- `p_holm` applies Holm's family adjustment across both directions of every eligible pair after the maximum-lag comparison. It covers this call's selected family only. Automatic screening remains exploratory. With 20 pairs and 499 rotations the smallest adjusted value is at least 0.04. Increase `null_draws` for finer resolution on long runs, or prespecify the pair of interest.

The separate lag-five projection compares a constant and five target lags against the same terms plus five source lags. `delta_r2` is the in-sample increment in explained variance. The residual-sum-of-squares F statistic uses 5 and `n_lag5 - 11` degrees of freedom. `p_f_lag5` relies on the linear model's innovation assumptions. `p_f_holm` adjusts this family separately. Rank deficiency, an essentially perfect fit or fewer than 80 complete lagged observations leave this test unavailable. The projection is pairwise, so shared drivers and unobserved processes can generate a predictive link. No fitted coefficients enter the runtime.

### Unit-invariant joint information

For a nonsingular Gaussian correlation matrix $R$ of the selected channels, the implemented formulas in bits are

$$
 TC=-\tfrac12\log_2\det R,\qquad
 DTC=\tfrac12\left(\log_2\det R + \sum_i \log_2 (R^{-1})_{ii}\right),\qquad
 O=TC-DTC.
$$

To derive the middle expression, sum the entropies of each leave-one-out set and subtract $p-1$ copies of the joint entropy for $p$ variables. The Gaussian constants cancel. Each minor determinant equals $\det R\,(R^{-1})_{ii}$. One joint log determinant survives. For two variables both dependence measures equal mutual information and O vanishes. The tests check this identity and an independent marginal-determinant computation. Windows with missing values, gaps, constant channels, or a minimum-to-maximum eigenvalue ratio at or below 10⁻¹² are excluded with a reason. This diagnostic describes linear Gaussian dependence, including the sign of the redundancy–synergy balance under that approximation. Results depend on channels, timescale and sample support.

## Replay the original studies

```sh
python -m mirum_analysis.flow_replay Mirum_Analysis_Tools-20261213-185642.zip
python -m unittest discover -s tests -p test_flow.py -v
```

The replay reads four SHA-256-pinned members directly in memory. It never imports archived scripts or modifies original evidence. The original archive SHA-256 is `626955c48723fd7f0807f874b8af8749c875fb1641d1c4d0c51fd5ba163cc395`.

**VDM macrostate result.** All 264 published directed lag rows from the 68,403-tick input matched. The largest discrepancy was below 3 × 10⁻¹⁶ bits, with identical triple counts. For example, reward to coverage in state 0 at historical lag 0 returned 0.140055997978628 bits on 40,298 triples. Use `transfer_entropy(x, y, lag=1, bins=8, state=macrostate, level=0)` to reproduce that alignment. The historical lag is the additional lookback before the target's previous tick. Add one to express it as the source-to-target distance used here. The helper requires complete, equally spaced arrays and matches the three endpoint states, exactly as the archived estimator did. It does not assign state labels.

**Aura correction.** Re-evaluating the older formula reproduced all 766 archived O-information values within 4 × 10⁻¹² nats. The historical DTC sum used `log(det(minor)/det(covariance))` for every dimension, omitting the surviving joint determinant above. On ticks 9343–9492, multiplying only the complexity measurement by 1,000 changed historical O from −26.238869 to −19.331114 nats. With the same covariance ridge and natural logs, restoring the missing term alone gave +1.469097 nats on the original scale. The new correlation-based estimate gave +2.698953 bits on both scales.

Of 766 windows at the historical 150-row width and stride 10, 30 crossed tick gaps and 234 additional windows had constant or singular channels. The following comparison uses the same **502 eligible windows** and the original nine Aura measurements.

| Computation | Positive O | Negative O |
| --- | ---: | ---: |
| Archived formula and ridge | 0 | 502 |
| Restore joint determinant, keep historical ridge | 385 | 117 |
| Restore joint determinant, remove unit-dependent ridge and use correlations | 334 | 168 |

An independent check from the explicit principal minors matched all 502 signs. Its largest numerical discrepancy was below 5 × 10⁻¹² bits. The nearest estimate to zero was 0.002668 bits in magnitude.

**Coverage sensitivity.** Each of the 234 additional exclusions had a constant `log_text_words` column. Keeping the same eight other channels across every window gave 317 positive and 419 negative estimates on all 736 contiguous intervals. Of the 234 newly measurable windows, 232 were negative. On the 502 shared windows, 19 estimates changed sign under the panel change. The nine-channel result therefore selects periods in which this text statistic varied. The eight-channel result describes a different joint distribution and is reported separately.

The archived inference of negative O throughout this series depends on a measurement artifact. Window counts describe overlapping intervals. They cannot support a population significance test as independent samples. Use the replay's exact input panel and exclusion rules for this comparison.

### Instrument provenance

All paths below are relative to `Analysis_Tools/` in the original ZIP.

- `vdm_data_analysis/bundles/vdm_leadtime_macrogoal_te_v1/scripts/run_leadtime_macro_te.py` provides the quantile, endpoint and conditional-frequency definitions. The replay uses its `inputs/tick_table_1k.csv.gz` and `tables/macrostate_te_lag_sweep_key_pairs.csv`.
- `vdm_data_analysis/bundles/vdm_high_impact_scalar_analysis_v1/scripts/run_all.py` uses the same one-step quantity. Its larger lag changes the conditioning lag too. The new sweep holds target history at one sample.
- `Mirum_Cognition_Analytics/Mirum_Cognitive_Runtime_Paper_Reuse_v0.1/mirum_regime_observer.py` motivates the circular-shift alignment control. `Mirum_Cognition_Analytics/Mirum_Cognitive_Dashboard/dashboard_engine.py` supplies the pairwise lag-five comparison. `Mirum_Cognition_Analytics/Mirum_Causal_Research_Bridge_v0.1/RESEARCH_INSTRUMENT_REUSE.md` identifies duplicate clocks in the historical unified table. Those rows need upstream resolution.
- `tools/data_analysis/04_higher_order_info/f7_infoflow_higherorder_landscape.py` consumes Aura O, TC, DTC and incremental prediction tables. `vdm_data_analysis/Aura_VDM/aura_analysis_bundle/scripts/run_consciousness_suite_aura.py` contains the original `gaussian_mi_matrix`. Replay uses `data/timeseries/timeseries_core_renamed_Aura.csv` and `tables/window_TC_DTC_O.csv` from that Aura bundle.
