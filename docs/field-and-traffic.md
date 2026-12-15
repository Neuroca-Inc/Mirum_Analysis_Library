# Variance, workload and traffic

Use one external tick table per recording and fresh working directories outside the package. These offline commands use NumPy and SciPy. The CSV readers use pandas. See [field clock](field_clock.md) to measure modulation and [phase locking](phase_lock.md) for cyclic alignment and step changes.

## Calibration and evaluation

```sh
python -m mirum_analysis.rhythm "$TICKS" "$OUT/rhythm" --fit "$A" "$B" --evaluate "$C" "$D"
python -m mirum_analysis.pace "$TICKS" "$OUT/rhythm/result.json"
```

Choose consecutive records on [A,B) for calibration and [C,D) for evaluation, with B ≤ C. Each stretch needs unique integer `t` or `tick`, increasing `ts`, positive `avg_weight`, `omega_mean` and `sie_gate`. Calibration needs `ute_in_count`. Evaluation needs a varying nonnegative `firing_var`. The `pace` comparison also needs `active_edges` and checks the input bytes against the calibration receipt.

Choose `--frequency`, `--domain`, `--amplitude` and `--population` for the field producer. Defaults are 0.02 cycles per timestamp unit, 1.15625, 0.5 and 1,000 cells. The calibration estimates phase from decay after five consecutive quiet records. The mean calibration gate excludes the first `--warmup` rows (default zero). The opening evaluation row uses its own timestamp, then the previous timestamps drive the model. The variance path starts at stationary variance and evolves without resets. Inspect the separate observed one-step innovations in `prediction.csv`.

Each trajectory uses its own strict upper quartile for excursions. Read the trajectory overlap, correlation and squared-error fit together. The negative Welch slope uses 0.005–0.15 cycles per tick. Both commands accept `--seed` and `--replicas`. At a given seed, conditions use the same random draws. The timing comparison contrasts constant drive, elapsed time, uniform step and work-based phase. Work accumulates the active-edge count divided by its inclusive running mean. An endpoint match conditions the comparison on the observed final duration.

## Local equation and the fluctuations it predicts

For this model family the deterministic field term is D[0.25 W(1−W)−0.1 W]. Its positive fixed point is 0.6. The derivative there is −0.15 D. Write u for modulation times gate. The linearized departure contracts by a = 1−0.15 D u. Independent per-cell uniform noise in [−0.02,0.02] times u has variance s² = (0.02 u)²/3. For population variance v across N cells, the expected update is

$$
E[v_{t+1} \mid v_t] = a^2 v_t + (1-1/N)s^2.
$$

The conditional variance of this update under the linearized independent-noise model is

$$
4a^2 v_t s^2 /N + (1-1/N)^2[9/5-(N-3)/(N-1)]s^4/N.
$$

The first term comes from the centered field–noise cross product. The second uses the uniform fourth moment. The cross covariance vanishes by symmetry. The script approximates this scalar innovation by a Gaussian of that variance. The controls check this variance rule on known small populations. The approximation omits spatial interaction, feedback evolution, clipping, nonlinear corrections and receptor updates. Conditional paths are measurements of this approximation, never Mirum trials or additional seeds.

## Text context and recurring hubs

```sh
python -m mirum_analysis.cycle_context "$TICKS" "$OUT/context" --period "$PERIOD" --signals firing_var
python -m mirum_analysis.returns "$TICKS" "$HUBS" "$OUT/returns" --bridge 2 --min-lag "$LAG"
```

Both readers use `t` or `tick` and `ute_text_count`. The cycle reader needs `ts` and one or more selected fields. Preserve missing observations as empty rows on the tick grid. It fits offset, sine and cosine separately for complete cycles at four quarter-period origins. Compare amplitudes and fit quality in `cycles.csv`. Zero, mixed, continuous and birth intervals have separate summaries.

For `returns`, provide a snapshot CSV with `tick`, `top_hubs_json` (a fixed-length list of unique cell IDs) and optionally `N`. The reader infers the hub count and reports Jaccard overlap for pairs separated by more than the chosen lag. `--bridge` bounds brief quiet interruptions. `--offsets` selects boundary lags for active synapses and `--signals` selects fields for one-tick differences. Inspect `overlap.csv` for each snapshot’s overlap with the first episode’s recurring hubs.

## Walker arrivals

```sh
python -m mirum_analysis.visit_counts "$RUN" "$OUT/visits"
```

Use one continuous session from birth with a Germ and matching events and pulse logs. The full stream is checked against visit counts and coverage. `--start` and `--end` restrict the summary to a half-open tick interval, defaulting to all observations. The traffic table includes the entire checked series.

Arrival entropy uses positive-hop destination counts. For n arrivals, log(n) − H is the arrival-weighted mean log multiplicity. Empty ticks have explicit counts and zero entropy. The seeded shuffle preserves counts at each tick, surface and hop and pooled destinations per surface and hop. Set `--draws` for the null ensemble. Spectral summaries need ten positive-power bins in the frequency band.
