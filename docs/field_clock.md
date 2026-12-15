# Field clock from recorded means

Use measured mean decay and the previous field mean to compare competing clock coordinates. Use [periodicity](periodicity.md) for a general signal without a measured decay term.

```sh
python -m mirum_analysis.field_clock "$TICKS" --period "$PERIOD" --beta "$BETA"
```

The command reads a CSV or compressed CSV, checks the input digest before and after reading, and writes JSON to standard output. Set the candidate period in seconds and the positive decay coefficient to match the instrument question. Their defaults are 50 and 0.10. Select a different time column with `--time` and a tick column with `--tick`.

## Observations

| Input | Use |
|---|---|
| Integer `t`, `tick` or `endo_tick`, timestamp `ts`, `avg_weight`, `omega_mean` | Required for the clock comparison. Tick aliases are tried in the listed order. |
| `ute_in_count` | Select single quiet observations and runs ending in at least `--quiet-rows` consecutive quiet observations, default five. |
| `active_edges` | Build the work coordinate. With `active_synapses`, check alignment against the prior tick. |
| `firing_var`, `sie_gate`, optional `a_mean` | Check a specified field model on quiet observations. |
| `phase`, `evt_phase`, `vt_walkers`, `connectome_entropy`, `vt_coverage` | Auxiliary observations and clock-interval rank correlations. |

Use consecutive integer ticks beginning at any tick. Keep missing slots as rows with blank observations. Timestamps must increase across all valid observations and mean weights must be positive. A fit needs at least four adjacent pairs, a varying target and a full-rank design. A gap splits the data into contiguous blocks. An unavailable diagnostic has a null value or an empty collection.

## Recover the modulation

For the model $\omega_t=-\beta D m_{t-1} M_t$ with $M=1+h\sin(2\pi f x)$, the quotient $-\omega_t/(\beta m_{t-1})$ estimates the domain factor times modulation. Fit an intercept, sine and cosine at $f=1/P$ in each coordinate. The intercept estimates $D$ and the amplitude divided by the intercept estimates $h$. The reader repeats the calculation using the current mean. Compare previous seconds, current seconds and native ticks in `fits`. The tick control interprets the same numerical period in ticks.

The first-block frequency estimate interpolates upward median crossings within the first contiguous block. It requires five crossings. The median interval centers a frequency search extending half a Fourier bin in each direction. A second search refines the estimate across all valid pairs. Examine the initial crossing spread alongside the best frequency.

The holdout fits the previous-time harmonic using the first block’s eligible quiet runs. It scores later blocks without refitting or resetting the elapsed-time origin. Check both training and evaluation counts before interpreting the score.

## Compare work and elapsed time

Divide active edges by the inclusive running mean of active edges. A zero running mean gives a zero increment. Accumulate increments within an intact stretch, subtract the initial cumulative value and restart at gaps. Compare elapsed seconds, cumulative work, cumulative work scaled by another factor of frequency, work matched to the elapsed endpoint, and uniform ticks matched to elapsed duration. An interval needs at least six observations and positive accumulated work.

Each fit checks both ends of the same update interval and records the number of cycles. Endpoint matching uses the final elapsed time. The fit describes timing variation conditional on that duration. `intervals_spearman` reports associations of elapsed intervals with workload, entropy and coverage.

## Optional model checks

Supply `--domain` and `--sensitivity` together to enable a noise estimate. The phase shift comes from measured quiet runs. Expected growth uses $G=\alpha[m(1-m)-\operatorname{Var}(W)]$ with `--alpha` defaulting to 0.25. Residuals use the recorded field increment divided by gate and modulation, minus $D(G-\beta m)$. Only quiet observations with positive gate and modulation contribute. With `a_mean`, list candidate memory factors after `--memory-factors` to compare differenced growth over adjacent eligible rows. Supply `--noise-half-width` for a shared uniform-noise reference and `--population` for its independent-cell average. See [variance and traffic](field-and-traffic.md) for the moment approximation.
