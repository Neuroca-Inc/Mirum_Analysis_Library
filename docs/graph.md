# Read detached connectomes

Use this instrument to ask how a saved topology distributes connections, how the field varies over the graph, which vertices concentrate baseline traffic, and how those properties change between checkpoints. Every measurement runs offline. The reader leaves the recorded graph, Germ and living runtime untouched.

## Run

Point the command at a single file or one series, and give each report a fresh output directory. Replace the example locations with the paths to the extracted archives.

```sh
python -m mirum_analysis run /data/Mirum/verification/reference/engrams --only graph -o rc-graphs
python -m mirum_analysis run /data/Analysis_Tools/vdm_data_analysis/Aura_VDM/Aura_run_20260222_083552 --only graph -o aura-graphs
python -m mirum_analysis run /data/Analysis_Tools/Mirum_Walker_Bus_20261213/snapshots --only graph -o walker-graphs
```

The Python API exposes the CSR and the node field for further work. Use the common dispatcher for an input manifest and saved report.

```python
from mirum_analysis import graph

snapshot = graph.load_snapshot("state_17160.h5")
out_degree = snapshot.adjacency.indptr[1:] - snapshot.adjacency.indptr[:-1]
result = graph.analyze("snapshots", seed=0, kmin=5, top_k=20)
for row in result["tables"]["snapshots"]:
    print(row["file"], row["degree_gini"], row["weak_components"])
```

## Input contract

Use a flat directory of related snapshots. The dispatcher also recognizes a single child named `engrams` or `snapshots`. The reader takes direct regular HDF5 and NPZ files and `state_<tick>.json` files. It ignores directory symlinks. Select files individually in mixed directories containing raster or other non-graph arrays.

| Family | Topology and field | Clock |
|---|---|---|
| Mirum full Engram v2 | `entity/sparse_topology` carries N, row_ptr, col_idx. `entity/neural_substrate` carries W. `adc_and_announcements` supplies the ADC territories. | `tick` is completed_tick. The suffix t000000000100 names next_tick 100 and the measurement belongs to tick 99. |
| Legacy HDF5 | `sparse/row_ptr`, `sparse/col_idx`, `sparse/W`, optional `adc_json` | Numeric suffix of `state_<tick>.h5` or `.hdf5`. |
| Detached NPZ | `row_ptr`, `col_idx`, optional scalar `N`, optional `node_field_W` or `W`. Pickled objects are disallowed. | Optional integral tick or state filename. Seed numbers supply no time information. |
| JSON object | Same keys, integer index arrays and optional `territories` list with id, mass and optional key. | Same clock convention as NPZ. |

Pointers start at zero, are nondecreasing and end at the column count. Each row represents outgoing directed arcs with zero-based targets. Repeated arcs are rejected. Loops are preserved in degrees and counted separately. Each present W vector has exactly N finite numbers. For instance, this JSON represents two reciprocal links sharing one hub.

```json
{"N":3,"tick":40,"row_ptr":[0,2,3,4],"col_idx":[1,2,0,0],"W":[0.68,0.54,0.60],"territories":[{"id":1,"mass":6},{"id":5,"mass":4}]}
```

HDF5 uses h5py when installed. A read-only Linux 64-bit adapter also supports system libhdf5 1.10, 1.12 and 1.14. The reference replay used 1.14.5. Both readers check local links, storage and built-in filter IDs. Use trusted, completed files. The HDF5 path parses binary data through the installed native library. For Engram v2 the projection checks Germ identity, boundary clocks, three owner descriptor digests and the physical array hashes for CSR and W. A runtime restore requires all owners and the original restore procedure.

## Read the report

Tables appear under `tables/graph/`. An unavailable measurement is blank. An absent table means that no rows were available for that measurement.

| Table | What to read |
|---|---|
| snapshots | Clocks and source layout, degrees, directed arcs, reciprocal pairs, isolated vertices by subtraction, exact weak component counts across all vertices, W moments, degree correlations, stationary concentration, ADC mass and entropy, projection status and eigenvalues. |
| out_degrees | The entire out-degree histogram, including zero-degree vertices when present. |
| hubs | Top K by decreasing out-degree and then increasing vertex ID. Includes W, equilibrium occupancy and grid cell when available. |
| territories | Persistent ADC ID, recorded channel key, mass and within-snapshot share. A missing ID uses the entire two-part key. |
| projection | Occupied cells on a 32 × 32 offline spectral grid. Sum stationary_mass across displayed cells to get the share of the full graph represented. |
| drift | Consecutive snapshots with increasing tick, matching dimensions and layout. For v2, the Germ and branch must match and sequence must increase. |

**Degree inequality.** Ordinary Gini operates on recorded out-degrees, including zeros. `legacy_shifted_gini` separately reports the earlier instrument’s result after subtracting the minimum. At Aura tick 17160 these are 0.440744 and 0.766353. The minimum out-degree was 9. This distinction changes any cross-run inequality comparison. The continuous exponent proxy uses 1 + n / Σ log(k / kmin) for k ≥ kmin and a defined denominator. It provides a tail description. A scale-free claim would require a discrete fit, goodness-of-fit controls and competing tails.

**Walk baseline.** Each nonempty row splits mass uniformly across its neighbors. Positive constant-per-row weights cancel under normalization. Empty rows reset uniformly. Each step adds a uniform reset probability of 10⁻⁶. The iteration stops when successive L1 change falls below 10⁻¹² or the work budget is exhausted. Nonconvergence leaves the corresponding masses blank. This walk gives an equilibrium reference. The recorded scouts use their own policies, state and event history.

**Geometry.** On the largest weak component, the historical projection convention multiplies each row by positive W, then symmetrizes. The `geometry_weighting` column identifies the unit-arc fallback if W is absent or nonpositive. W retains its physical meaning as a vertex field. The projection uses normalized Laplacian eigenvectors 2 and 3. Their largest absolute entries orient the signs. Each axis spans the component with a 2% margin. The sparse eigensolver uses the supplied seed, tolerance 10⁻⁸ and at most 128 restart iterations. Repeated spectral axes, components under five vertices, lack of convergence and graphs above 25,000 vertices or 500,000 arcs have an explicit projection status. Compare distributions across snapshots unless you have independently aligned the coordinate frames. Grid positions are constructed from saved adjacency.

**Change.** Arc and hub Jaccard use intersection over union. Two empty arc sets score 1. ID-aligned W drift is mean absolute difference. Confirm persistent vertex indices and common lineage before interpreting arc turnover as rewiring. For ADC, align the union of territory IDs and assign zero mass to absent IDs. Normalize each nonzero total to p or q. Stability equals 1 − ½ Σ |p − q|. Hellinger distance equals √[½ Σ (√p − √q)²]. Entropy uses base 2 and positive mass shares. Empty or zero-total populations have no normalized comparison. Compare territory IDs separately from key buckets because a channel may acquire a different territory.

The working set holds two adjacent sparse graphs plus bounded spectral work and report tables. The reader caps input at four million vertices and 32 million arcs per graph, 256 MiB per binary dataset and 32 MiB per JSON file. Each walk allows at most 256 iterations, reduced to max(4, floor(64,000,000 / (N + arcs))) on larger inputs. The pipeline never constructs a dense vertex-by-vertex distance matrix.

## Reproduce the reference checks

From the project root with the two source directories available, run the following command.

```sh
MIRUM_GRAPH_RC=/data/Mirum/verification/reference/engrams \
MIRUM_GRAPH_AURA=/data/Analysis_Tools/vdm_data_analysis/Aura_VDM \
python -m unittest discover -s tests -p 'test_graph.py' -v
```

Six self-contained controls cover sparse validation, empty support, absent clocks, numeric ordering, changed territory sets, a path with a known spectrum, an isolate and checksum failure. Supplying the two paths adds the two source comparisons.

| Recorded input | Executed check |
|---|---|
| Mirum v0.6.0-rc.1, `verification/reference/engrams` | The ten Engram hashes matched `engram_custody.sqlite3`. All ten completed ticks, next ticks, node counts, active counts, directed arc counts and mean degrees matched `structural_history`. Largest absolute Gini difference was 5.56 × 10⁻¹⁷ or less. |
| Aura, `Aura_run_20260222_083552` | All five ordinary degree Ginis and four interval edge Jaccards and ADC stabilities matched the supplied CSV values. Largest absolute differences were below 10⁻¹⁴ for stationary Gini, 2 × 10⁻⁹ for W drift after float64 accumulation, and 7 × 10⁻⁶ for the three reported nontrivial eigenvalues. |
| `Mirum_Walker_Bus_20261213/snapshots` | Both detached topologies have 3,000 vertices. The first has 62,814 arcs, the seed9127 graph 62,894. Both are fully reciprocal and weakly connected. The absent clocks correctly suppress temporal comparisons. |

At completed tick 99 the rc.1 checkpoint had 999 active vertices and two weak components including the isolate. The runtime stored a component lower bound of one. At tick 999 all 1,000 vertices participated in a single component. The initial and final directed arc counts were 21,040 and 15,268. For ticks 899 → 999, the top-20 hub Jaccard was 0.25, arc Jaccard 0.02198645 and ADC Hellinger distance 0.02138051.

The implementation draws on `tools/data_analysis/02_snapshot_connectome/01_compute_snapshot_metrics.py`, `02_h5_structural.py`, `run_connectome_geometry_projectionmap_analysis.py`, the original Aura `tables/connectome_geom_tables` and `tables/h5_engram_analysis` references, and the rc.1 `vdm_rt/engram` container and owner exports. The legacy node correspondence script constructs a dense cross-snapshot assignment cost. This path deliberately retains recorded IDs, checks the clocks and exposes their overlap. It leaves reindexing as a separate hypothesis.
