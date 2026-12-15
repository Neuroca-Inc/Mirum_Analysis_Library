# Mirum runs in Nexus

Nexus launches a fresh Python process for one trusted external runtime. It writes each recording under a new job's `run/` directory. Keep the installation, inputs and writable workspace on separate paths on the work volume. The launcher uses an in-memory startup directory and private shared-memory rings in `/dev/shm` on Linux.

## Birth, replay and continuation

Hand configuration sets the name and surname prefixes, seed, neuron count, initial degree, walker count and hop limit. Spawn replaces the supplied seed with a fresh 32-bit value from the operating system. The runtime derives the Germ name and digest from the native birth configuration, genesis UTC and runtime fingerprint. Run duration, messages, clock selection, pacing and retention belong to the session.

Replay reads the original birth settings and starts at tick zero. Continuation reads the saved boundary, including the clock mode and queued receptors. For an archived rc.2 checkpoint, keep its matching external device state in the original folder for the initial import. Legacy files lack Nexus elapsed-time measurements. The imported clock records its legacy origin tick and begins counting elapsed seconds there. Every newly written Nexus Engram contains the device, Germ, clock and model state in one HDF5 file. It can be moved on its own and continued using the matching runtime installation.

Each save uses a single child process with a copy-on-write snapshot of the completed boundary. The child serializes, verifies, syncs and publishes the HDF5 file. It prunes only earlier files it created in this job, after successfully publishing a replacement. A later save waits for a pending save if necessary. Checkpoint intervals use absolute next-tick numbers. The **Keep saves** count includes the final save.

## Clock measurements

| Selection | Stock rc.2 | August modulation branch |
| --- | --- | --- |
| Native | Endogenous tick index | Runtime profile's selected clock |
| Work | Stage 2 work coordinate for comparison | Native Stage 2 work drive |
| Wall | Active seconds for comparison | August drive supplied with active seconds |

Stock rc.2 has no elapsed-time input to its field step. The August branch has an explicit `field_elapsed_s` input. The launcher routes this argument in the isolated process. Work supplies the stepper's own work mode. Wall supplies monotonic elapsed seconds with pauses and downtime removed. The selected comparison coordinate is in `clock_value`. The actual drive appears in `field_mode` and is one of `tick`, `work`, or `wall`.

Each completed update records raw Unix time at tick start, cumulative wall and active seconds, time between completed boundaries in active seconds (`tick_s`), and the current update duration from the pre-ingest hook (`update_s`). The interval between boundaries includes active pacing and costs incurred after the preceding boundary. The first sample begins at the first active input hook. The final save and shutdown occur after the last measurement. The mean uses the new session's measured active interval, divided by completed updates.

The work coordinate accumulates `0.02 × E / mean(E)` in the reference profiles. E is the pre-update active edge count. The running mean begins at the first nonzero count. August's native work profile supplies the coordinate directly. On the wall profile, `field_elapsed_s` gives the exact in-step time. It precedes the completed boundary's `active_s`. Measured wall-driven trajectories depend on execution speed even after a correct restore.

## Streams and controls

The launcher connects to the existing journal writers. A dedicated C++ process reads bounded shared memory and appends JSONL. Each output in the recording has the full Germ name and 64-character digest, a role, and UTC timestamp. The job's `driver.json` and `status.json` are controller metadata outside the recording.

- `events`, `motor_traces` and `pulses` carry native records. Pulse JSON preserves the runtime's key order, whitespace and line endings for byte comparisons.
- `telemetry` contains the sixteen driver signals, tick and clock measurements. `bus` retains every announcement and the nine subscriber positions. `maps` records each touched node's final value and update tick, including both ends of memory diffusion. The first resumed sample includes all visited entries. Subsequent samples contain sparse updates. Each map supplies its own per-tick retention factor.
- `aperture`, `motor`, `ute` and `chat` expose aperture settings, releases, literal output, feedback and input delivery. Chat shows accepted and rejected units. External input may be applied in a later tick. Native receptor IDs link each delivery stage in the motor journal.
- `journal_status` gives counts and byte totals. Missing rows produce `journal_gaps` and fail the run's journal verification. A single record larger than its ring's byte arena fails with a size diagnostic. Increase the ring budget before rerunning that profile.
- `end` closes a successful or intentionally stopped session. A continuation's `parent` records the starting file hash, boundary and pending input for offline checks.

Pause and stop act at a pre-ingest boundary. A message sent while paused can enter the native UTE queue there, with no tick advance. Stop seals the command channel and offers any accepted messages before the final save. A paused-at-birth stop can create a boundary with completed tick −1 and next tick 0. An experiment uses its predeclared message schedule. Live text is disabled for those jobs. The native acceptance and rejection rules still apply.

## Reproduce the checks

Build the transport and set `TMPDIR` to an existing scratch directory on the work volume. Use the runtime's Python environment with the Analysis Library dependencies. Run from the distribution root.

```sh
make -C native/transport
export MIRUM_RUNTIME=/path/to/Mirum_v0.6.0-rc.2
export MIRUM_AUGUST=/path/to/August/source
python3 -B tests/test_driver.py -v
NEXUS_REFERENCE_PARITY=1 python3 -B tests/test_driver.py RuntimeIntegration.test_native_pulse_identity_and_continuation -v
```

The first command set tests both clock routes, pause, ordered messages, stop and restart. Omit `MIRUM_AUGUST` to skip its branch-specific test. The reference parity case requires the original `verification/reference/germ.json` in the rc.2 tree. It runs the same Germ through a separate untapped native process and through Nexus, checks every pulse byte using the divergence instrument, compares the streamed maps with the HDF5 state at two boundaries, then resumes from the earlier save and checks the remaining pulses.
