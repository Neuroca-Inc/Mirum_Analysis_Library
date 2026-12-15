# Single-file continuation

The format adds `mirum.nexus.engram.v1` to the native `vdm.full_entity_engram.v2` container. The original byte arrays and descriptors are authoritative. Internal HDF5 hard links expose them under the public hierarchy without making another copy. The root identifies the Germ, runtime, completed tick and next tick. The filename tick is the **next** tick. A stopped birth has completed tick −1 and next tick 0.

| Group | Content |
| --- | --- |
| /germ | Canonical birth configuration, timestamp, source digest, name and Germ ID |
| /boundary | Completed tick, next tick, branch and sequence |
| /lineage | Parent digest, sequence and boundary if present |
| /state/neural_substrate | Neuron, pulse and SIE-v2 state |
| /state/connectome | Sparse topology, random state, fragmentation, local topology |
| /state/intrinsic_dynamics | SIE and B1 detector |
| /state/walkers | Walker families, budgets and random states |
| /state/maps | Cortical maps and engine reducer. Pulse surfaces live in the native pulse owner. |
| /state/territories_and_announcements | ADC, boundaries and pending bus observations |
| /state/event_reducer | Engine reducer link, independent loop reducer and additional pulse fields |
| /state/sensory_input | Aperture, adaptation, lateral inhibition, ordered UTE queue |
| /state/motor | Motor state, gates and counters |
| /state/reafference | Pending consequence state |
| /state/device | Virtual keyboard and device environment |
| /state/runtime | Loop values, native random state and clock |

Each save uses a separate copy-on-write child. One save may be outstanding. A second save waits for publication of the previous boundary. Final close waits for the child and journal drain. A temporary file is validated by reading the saved owners and comparing raw state before publication. Retention only prunes files published by the same new job. Abrupt system failure can leave an unpublished temporary file. Continue from a verified published boundary.

Reading checks the digest, advertised filename identity, branch and sequence, clock, device, component hashes and owner boundaries. Validation precedes adoption into an isolated runtime. The index never needs to rehydrate model state. The portable object holds the state needed by the matching runtime. The executable runtime source is separate and identified by its digest. Keep the external runtime version that produced the file.
