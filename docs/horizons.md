# Horizons and movement feedback

Run the file instrument on a closed native run root. Set `RUN` to the directory containing `germ.json`, `engrams/` and one `session-*/`.

```sh
python -m mirum_analysis run "$RUN" --only horizons -o "$OUT/horizons"
```

The instrument reads the Germ, session end record, pulse and motor streams, full HDF5 engrams and any paired device checkpoints. It supports native membrane launches from tick zero, version 4 pulse state and one address per sensory feature. The log reader accepts plain, gzip and Zstandard files and native rotations. Use h5py or the [graph reader](graph.md) system adapter. The test fixture writer requires h5py. The analysis uses the birth seed in the Germ. The analysis seed has no effect.

## How close did the walkers and neurons come to their limits?

* **horizon_surfaces** counts launches, visits, positive-hop traversals and endings by map. Ordinary routes use the configured hop limit. The sentinel has one hop. A horizon ending delivers its last signed deposit. A failed transition with `no_edge` has no delivery on that update. Earlier successful hops still count. Unresolved walkers were active at the end. Each map's launches equal its two endings plus unresolved walkers. Waiting families have yet to launch.
* **parameter_bounds** counts each recorded post-update value equal to the limit. A transition from another value is an entry. A second update at the same bound is a stay. Counts also show cells initially at the limit, distinct cells updated to it, first contact and cells at the final boundary. The native tau bounds are 15 and 25 updates. Threshold bounds are 0.018 and 0.045 in membrane units. A contact alone cannot reveal the proposed value before clipping. The instrument replays the two birth draws from the pulse implementation with the recorded seed and its native stream identifier 38023. It checks the birth scale, each prior value and eligibility against the preceding firing list. The full tau, threshold and pending deposit vectors must match every recorded boundary.
* **decisions** counts observed firings by tick. For a firing at tick *t*, the signed arrival sum comes from the previous update. For each selected group, hold the measured prior state, route, parameter update and other inputs fixed and subtract its signed sum from the recorded voltage. A change requires the remainder to be strictly below the current threshold. Equality still fires. The four comparisons remove all terminal deliveries, only ordinary terminal deliveries, only sentinel deliveries or all arrivals. They overlap. Signed cancellation also lets one terminal delivery matter when the whole group has zero effect. The `any_single_terminal` field counts firings with at least one such individual change.
* **margin_crossings** records each changed decision and the corresponding voltage, subtraction, remainder and threshold. One firing can appear several times. These comparisons cover only observed firings and only the immediate decision. They cannot count blocked firings, follow a changed history, or predict what an extra hop would do. Final-tick deposits lack a subsequent decision in this recording.

## Where did the movement signal arrive?

The readout derives receptor addresses from the saved aperture salt and the device's proprioceptor identity before inspecting traffic. For each native dark feature (`ute_dark_field`, `ute_occluded`, `dark_len_bucket:0`) it hashes the receptor key with the runtime's eight-byte BLAKE2b address function and reduces it modulo the recorded neuron count. Colliding addresses share a row. An exact match requires a prior motor release, positive previous aperture dark gain and an ordered final somatosensory batch matching the derived recipients. The native receipt must confirm the recipient set. A matching batch measures delivery. Its role in later traffic is a separate question.

* **shared_receipts** counts matching batches at each tick with the first matching motor identifier, release tick, previous aperture state, channel and amplitude. Several channels can share a tick.
* **movement_sites** reports actual after-minus-before stimulation by recipient for the matching batch, all somatosensory batches and reafference. It also gives first firings, arrivals and their totals. Somatic rank counts strictly larger totals plus one. **movement_leaders** lists the ten highest somatosensory totals across all recipients, retaining encounter order for ties.
* **internal_pairs** gives first observed edge addition and all recorded hops between two derived recipients. The `origin_elsewhere` count covers walkers launched outside the shared set. Counts cover the whole session and combine both directions. First addition can be absent for an inherited edge. These counts alone do not imply that the shared input generated those routes.

If the complete device series is absent, recipient matching is unavailable. Its counts are null, its tables empty and the independent pulse and somatosensory totals remain readable. A partial device series fails. A complete series must pair one-to-one with the HDF5 checkpoints and retain branch, Germ and receptor identity. Boundary times refer to the next update after the completed tick. Checkpoints sort by native name and must end at the session boundary. The reader rejects resumed fragments, inconsistent schema or state, malformed closures, interrupted paths, missing launches and cursor or count disagreements. Discovery inspects filenames and small metadata. Analysis verifies the detailed streams. Every consumed file is declared. Stream hashes use the uncompressed bytes.

The reader streams the two journals separately. Working memory includes the current checkpoint, cell vectors, active and waiting walkers, aperture and motor history, per-tick decisions and each changed comparison. Output size increases with run duration and the number of changed comparisons. No runtime code is loaded and no dynamics are changed.

## Controls

The tests exercise threshold equality, signed contributions, receptor addresses, closure order and device coverage. With h5py installed they generate a miniature checkpoint in a temporary directory and compare the same recording with and without device metadata.
