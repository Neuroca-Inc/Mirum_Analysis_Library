# Field variance and open-loop comparison

`field` reconstructs the W vector at each endogenous tick of one closed Mirum experiment. The scalar called `firing_var` is the population variance of W across neurons, sampled after receptor returns and before the field update. The value called `avg_weight` samples the mean after the update. The count of membrane firings is `pulse_spikes`.

## Run

Use the directory containing `germ.json`, `engrams/` and one or more consecutive `session-*` directories. Start at the recording root, above its session folder.

```sh
python -m mirum_analysis run "$RUN" --only field -o "$OUT/field"
python -m mirum_analysis verify "$OUT/field" --inputs "$RUN"
```

The [graph reader](graph.md) supplies HDF5 access. Compressed Zstandard logs require zstandard. The reader leaves source runs intact.

## Supported recordings

This instrument covers three source-identified experimental descendants of 0.6.0-rc.2. The complete hashes in `mirum_analysis/field.py` select the law by byte identity. A renamed recording keeps its scientific identity.

| Runtime digest prefix | Label | Link policy |
|---|---|---|
| 33d0cd554bda | snow | Direct crossing reinforcement |
| d3a1eb6ebc3d | trace | Separate trace with survival under either quantity |
| 60ce75e88e42 | strength | Separate trace with survival under positive strength |

The common recording protocol has 1,000 neurons, k=12 at birth, a three-hop walker horizon, walker setting 27,000, membrane launch and a positive number of consecutive ticks starting at zero. The final session’s next tick sets the recording length. The recorded Germ provides any nonnegative integer seed. The analysis seed has no role in deterministic replay. Discovery checks the Germ, runtime identity, closed session receipts, filenames and the presence of at least one HDF5 checkpoint. A partial restart beginning at tick 900 is outside this protocol. Full analysis verifies every tick and actual HDF5 boundary. Ordered session folders must agree with their runtime, half-open boundaries and cumulative firing totals. Within each session, earlier `archived/*/` pieces precede the current tail. Truncation, duplicated keys, conflicting clock labels, unsupported runtime identities, changed field values and mismatched or repeated Engram boundaries stop the measurement.

The input receipt covers the Germ, runtime and end receipts, events and motor traces (plain, gzip or Zstandard JSONL), all supplied main-branch v2 Engrams at arbitrary completed ticks and an optional `graph.jsonl` stream inside the selected root. The latter must contain initial graph and per-tick field hashes. A graph file beside the selected root lies outside acquisition. Without an in-root graph stream the instrument emits all reconstructed hashes, verifies all checkpoint W arrays and every recorded mean and variance, and leaves `verified_field_hashes` null. It reads one log row or HDF5 checkpoint at a time, retains one compact sample per tick, the receptor batches and four vectors of 1,000 values. Birth sampling uses sparse pairs.

## Controls

Birth values and per-cell noise draws are identical in all four columns. The reader reproduces the initial graph and its random draw schedule independently. Subsequent structural proposals have a separate random generator. At each tick the field evolves by adding the gated sum of 1.1 × [0.25 W (1−W) − 0.10 W] and uniform noise between −0.02 and +0.02, clipping to [0,1] and storing float32. Replayed commands first add 0.01 times the recorded amplitude at the designated indices with clipping.

| Prefix | Gate | Receptor commands |
|---|---|---|
| actual | Recorded | Replayed |
| no_return | Recorded | Omitted |
| fixed_gate | Fixed | Replayed |
| open | Fixed | Omitted |

The fixed gate is the mean of this recording's observed gate over the last 300 ticks (the entire recording if shorter), applied from birth. These references condition on the reconstructed noise stream and a measured late gate. They predict field statistics only. They do not generate new walker, feedback or spike trajectories. Any numerical mismatch in reconstruction stops the calculation. Reproduce the original NumPy build when checking exact float32 equality across machines.

## Read the outputs

- `field_ticks` gives pre-update population variances, actual gates, spike counts, receptor batch counts, the post-update mean and a SHA-256 digest of the post-update little-endian float32 vector.
- `field_checkpoints` identifies the completed tick, next pre-ingest boundary and independently hashed W bytes.
- `field_windows` compares the full run, the available ticks from 100 onward and the last 300 ticks. Identical intervals appear once. Correlations are same-tick Pearson coefficients. The table includes gate wins and ties, root-mean-square differences and means. Constant inputs give undefined correlations.
- `welch_fits` and `welch_power` use the historical probe's exponent definition from tick 100 through the end. The slope is the negative fitted slope of log power on log frequency over 0.005–0.15 cycles per tick. Welch uses detrended Hann windows and 50% overlap. Each of the 1,024 and 256 requests clips to available support. For 1,000 ticks these become one 900-sample window and six overlapping 256-sample windows. Metric suffixes use the effective length. On 8,000 ticks the first window stays 1,024. Fewer than two post-startup samples leave both spectral tables empty. Constant series or fewer than three positive fitted bins leave the exponent undefined.
- The linear reference expands the constant-gate equation around W = 0.6. With persistence a = 1 − 0.165g the single-cell variance is (0.02g)² / [3(1−a²)]. It omits clipping and nonlinear drift. If a has magnitude at least one, a stationary reference is undefined.

## Checks and origin

This instrument ports the strength-only offline reconstruction (`field/reconstruct.py`, SHA-256 `6dcdd596177937cb54b77adc30135d025f59c53e0d82a1bf238cb6faf8027dc4`) to the native acquisition and checkpoint contract. It adds the two earlier runtime fingerprints. It uses the Welch definition from the historical catalog's `mirum_criticality_probe.py` (SHA-256 `38c5fc804108ef18211ed37359ef6ba7d8751ca50a61d4f49bff551ca1258fb7`). Tests compare the fitted exponent to the existing dynamics route, verify the original seeded graph and first W digest, reject a changed variance, and exercise the limiting case of a zero gate.
