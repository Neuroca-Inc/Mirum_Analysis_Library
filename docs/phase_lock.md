# Equal-cycle phase locking

Measure whether two signals repeatedly reach their peaks at the same relative phase. Choose the reference, target channels, period and coordinate explicitly. The first signal is the reference. A positive lag means **the reference peaks later**. The lag wraps at half a period.

```sh
python -m mirum_analysis.phase_lock "$TICKS" --time-column ts --period 50 \
  --signals sie_v2_valence_01 vt_entropy firing_var --seed 7 --draws 999 --shift-count 499
```

Supply a CSV or compressed CSV with consecutive integer ticks, a strictly increasing coordinate and complete signal columns. The tick column defaults to `t` and the coordinate to `ts`. Use `--tick-column` and `--time-column` to choose other names. The CLI requires an explicit `--period` and `--signals` list. Set `--first` and `--last` for **inclusive** bounds. Supply a period in coordinate units. The example uses 50 seconds if `ts` records seconds. A second clock or a different period is a separate analysis.

## How a cycle contributes

The default origin is the first retained timestamp. With `--origin`, the first complete boundary at or after the first timestamp starts the analysis. Intervals are half-open. The final boundary needs observed support. Inspect `cycle_count`, `rows_used`, `excluded_at_start` and `excluded_at_end`. The method requires at least two full cycles, each with at least four samples and resolved, nonconstant signals. Irregular sampling is allowed.

Fit each channel independently within each cycle using an intercept, sine and cosine at the supplied period. Let the sine coefficient be $a$ and the cosine coefficient $b$. Then $z=a+ib$ gives fitted amplitude $|z|$ and phase $\arg z$. Discarding amplitude for the locking calculation gives the unit vector $u=z/|z|$. Numerically unresolved phases raise an error. The mean relative vector across $K$ cycles is

$$
m = K^{-1}\sum_{j=1}^{K} u_{\text{target},j}\,\overline{u_{\text{reference},j}}.
$$

The phase-locking value `plv` is $|m|$. The lag in coordinate units is $P\arg(m)/(2\pi)$ for period $P$, undefined at near-zero concentration. Each cycle contributes once. Read each cycle's amplitude and fit R² alongside its phase. The leave-one-cycle-out range shows how strongly the concentration depends on a single cycle.

## Three controls

| Output | Preserved | Perturbed |
|---|---|---|
| `global_row_shift` | Reference values in their original circular order, target values and timestamps | Rotate the reference by a nonzero row offset and refit local phases at the original timestamps. With irregular timing, shifting rows changes the alignment with elapsed time. |
| `independent_cycle_phase` | Individual harmonic amplitudes | Rotate each cycle’s relative phase independently through a uniform angle. |
| `permute_reference_cycle_order` | Reference phase distribution and target sequence | Reassign reference phases to target cycles. A nearly constant reference phase can retain a large PLV after reordering. |

`--shift-count 0` enumerates all nonzero row rotations. A smaller positive count samples without replacement. The fit stores a cycle-by-offset array, so set a bounded count for long inputs. `--draws` controls the other two ensembles. The reported upper tail is one plus the number of controls at least as large as observed, divided by one plus the number of controls. Ties allow a tolerance of 10⁻¹². The seed generates separate random streams. Interpret each control against its own preserved quantities and check sensitivity to the chosen origin.

For period discovery, use [periodicity](periodicity.md). For interpretation of the recorded clock, see [field clock diagnostics](field_clock.md).

## Compare a step with a cycle

Choose a recorded tick in a complete cycle to fit an intercept and harmonic, a step with intercept, and the two combined. Choose `--at` for an explicit tick or `--drop` for an exploratory search. Both use the same column, origin, period and inclusive selection options as phase locking. The transition reader needs at least one full cycle.

```sh
python -m mirum_analysis.transition "$TICKS" --period "$PERIOD" --at "$TICK" \
  --signals firing_var vt_entropy --context 10
python -m mirum_analysis.transition "$TICKS" --period "$PERIOD" \
  --drop vt_entropy connectome_entropy --signals firing_var vt_entropy
```

With `--drop`, each supplied detection channel must have its largest one-tick decrease at the same tick. Ties select the earliest such tick. The output marks this exploratory choice with `post_hoc=true`. Choose response channels independently in `--signals`. The step begins at the chosen tick. The reader rejects incomplete cycles, a step on the first cycle row, gaps and rank-deficient fits.

Read the fit arrays in `model_signal_order`. The step coefficient measures the signed change in channel units. Compare amplitude, phase and R² across models to see how much a level change affects the apparent oscillation. An unresolved phase or constant signal’s R² is null. `--context` sets the number of ticks averaged per side, default one. The means use samples immediately before and from the chosen tick, limited by the requested interval. The output gives both actual counts.
