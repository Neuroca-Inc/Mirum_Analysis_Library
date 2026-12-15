# Nexus 2.0 verification

Use a fresh extraction on a Linux work volume. The external runtime, inputs, test recordings and experiment register stay separate from this package. The original 1.5.0 source intake and historical analysis checks are in [the prior release record](docs/release-1.5.md).

The public build contains 286 indexed source and support files. Both copies of the private study transcript were excluded from the source, the wheel and the companion ZIP. The original 1.5 intake record documents its own historical counts.

## Controls executed during implementation

| Check | Observed result |
| --- | --- |
| Untapped stock rc.2 vs Nexus, same Germ, 60 neurons, 72 walkers, seed 317, 1,000 ticks | All 7,498,028 pulse bytes identical. The bus delivered 21,977 observations. Every ADC and SIE cursor matched its producer. Pulse SHA-256 `48a0c7c9f6faebb38292e28d4f0b160b2aace4687bce846ce76ae34aeaae2689`. |
| Stock rc.2 reference Germ, 1,000 neurons, 27,000 walkers, 38 ticks | 46,362,401 pulse bytes identical, 147,131 walker observations. SHA-256 `5100d83b5b3878a333032405413d4ec060e4093be3de3834a8cf3bb289e0188d`. Sparse updates reproduced 6,323 entries at boundary 36 and 6,349 at 38. |
| Detached single-file replay after removing the source session | From 25 through 52, all 27 resumed pulse rows, native owners, both reducers, pending text and device state matched under matched clock inputs. Tested rc.2 and August native, work and wall modes. |
| Stop before first update | Fifteen pending text units survived the single-file save and were applied after continuation. |
| Runtime feeds and offline readers | A 14-tick rc.2 recording and a 14-tick August wall run each passed 15 signal and 51 journal checks. A continuation passed 64 checks. A deliberately truncated bus log failed validation. |
| Live monitor | All nine views exercised at two sizes. The C++ input test delivered the typed message into the command ring. A 120-tick recording yielded 25,196 observations and 20,680 map changes. The 1,113 map keys matched the native decayed values with zero maximum absolute difference. |
| Register | Full import, export and reimport. All 36,617 rows and 59 fields reproduced the input byte-for-byte. Counts were 85 experiments, 334 runs, 271 reanalyses, 27,162 checks, 8,700 files and 65 packages. Reimport added zero rows. |
| Controller | Manual Germ creation, replay, analysis, continuation, matched experiment with automatic comparison, receipt links, refresh, edits and export. Separate tests cover torn slots, wraparound, forced writer overrun, disk writer failure, invalid input, malformed CSV and conflicting Engram names. |

The 1,000-tick comparison took 97.82 s for the native control and 118.23 s for Nexus including startup and finalization, with other builds and checks running. Between tick starts 500 and 600, the control took 6.11 s and Nexus took 31.77 s. Repeating the same Germ in reverse order gave 56.36 s for Nexus and 69.12 s for the control. All four pulse files shared the digest above. These timings include startup and shutdown with no GUI. Concurrent host work varied, so the pairs do not isolate instrumentation cost. Active wall-clock trajectories depend on actual elapsed time. The exact wall-clock continuation test supplies the same active intervals and inserts a simulated offline gap of 1,000,000 seconds.

## Reproduce

In a Git checkout, run `sha256sum -c SHA256SUMS` in place of the first command below. Full inventory verification expects a clean archive without Git metadata or build files. Choose absolute external paths and a fresh directory for each smoke test and long run.

```sh
python3 -B -m mirum_analysis verify .
python3 -B -m mirum_analysis source verify
python3 -B start.py --build-only
make -C native/transport check-schema
make -C native build/test-live
export TMPDIR="$(realpath ../test-work)"
export MIRUM_RUNTIME="$(realpath ../Mirum_v0.6.0-rc.2)"
export MIRUM_AUGUST="$(realpath ../August/source)"
export MIRUM_REGISTER="$(realpath ../Mirum_Experiment_Register_20261215T204154Z.csv)"
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
native/build/test-live --test "$(mktemp -d "$TMPDIR"/monitor-XXXXXXXX)"
python3 -B tests/long_replay.py "$TMPDIR/long-replay"
export NEXUS_TEST_RUN="$TMPDIR/long-replay/observed/run"
python3 -B -m unittest discover -s tests -v
NEXUS_REFERENCE_PARITY=1 python3 -B tests/test_driver.py RuntimeIntegration.test_native_pulse_identity_and_continuation -v
for c in native work wall
do
  MIRUM_RUNTIME="$MIRUM_AUGUST" NEXUS_TEST_CLOCK="$c" python3 -B tests/test_engram.py -v
done
python3 -B start.py --smoke "$TMPDIR/frames" --workspace "$TMPDIR/ui-work" --input "$NEXUS_TEST_RUN"
```

Create the test-work parent first. Omit environment exports for unavailable external resources. Individual tests skip cases with missing inputs. The `NEXUS_TEST_RUN` variable accepts a completed recording from birth. Use a different test workspace from the input. Launching with `--smoke` uses Mesa's EGL pbuffer to render the actual desktop pages to PPM files without a window server. For live views, pass an additional `NEXUS_TEST_RINGS` directory produced by `native/build/test-live --publish`. The standard GUI uses GLFW. Native window-manager operations and physical integrated graphics require a desktop host.

The driver and instrument source are verified in place. Use `sha256sum -c SHA256SUMS` to recheck source files after compiling, when the native build directory contains new unlisted files. The CLI wheel inside the companion skill is for analysis use. Build and launch the desktop from this distribution.
