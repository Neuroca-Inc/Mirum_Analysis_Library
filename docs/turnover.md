# Structural turnover and paired histories

## Inputs and discovery

Use a closed native recording rooted at `germ.json`, with a continuous pulse journal from tick 0 and its session metadata. An enclosing directory containing `run/` also works. The dispatcher discovers turnover for complete membrane recordings with native HDF5 saves and a recognized or declared trail law. Use explicit turnover for other compatible sparse edit journals. Divergence is always paired. The first-zero comparison reads two completed trails analyses. Existing scalar comparisons continue to accept two recordings.

Point `A` and `B` at two recording directories. Set `OUT` to a separate work directory.

```sh
python -m mirum_analysis inspect "$A"
python -m mirum_analysis run "$A" --only turnover -o "$OUT/degree"
python -m mirum_analysis divergence "$A" "$B" -o "$OUT/boundary"
python -m mirum_analysis run "$A" --only trails -o "$OUT/a"
python -m mirum_analysis run "$B" --only trails -o "$OUT/b"
python -m mirum_analysis compare "$OUT/a" "$OUT/b" -o "$OUT/traffic"
python -m mirum_analysis verify "$OUT/traffic" --inputs "$OUT/a" "$OUT/b"
```

Equivalent paired entry points are `run A --only divergence --against B` and `compare A B --only divergence`. Add `--strict-germ` to any divergence invocation for literal fingerprint equality. Paired analysis accepts complete histories. No selection by arm, scalar signal or partial tick interval applies. All output folders must be new and outside the inputs.

## Turnover

The sparse graph after each update supplies undirected degree. The reader inverts the edits up to the earliest saved graph, then replays remove and add events in that order. It validates the number of links after each tick, the topology at every available HDF5 boundary and, if supplied, every degree and edge digest in the observer’s `graph.jsonl`. Graph re-creation happens in the reader only. The original recording stays read-only.

Rank positive scores. For score x, the cell is a definite top-20 member if at most 20 cells have score at least x. It is a possible member if fewer than 20 score above x. A stable order provides a reproducible display. Definite status is independent of display order. A definite returner is a cell with three ordered observations, first definite, then outside even the possible set, then definite again. The first such trajectory per cell is in `returners.csv`.

Full windows end at the last native tick and must have an observed graph just before their first tick. With 1,000 records, use 40–99 through 940–999. The graph at 39 precedes the first window. Degree membership and returners still use all 1,000 ticks. For active sets A and B in successive windows, the departure share is |A ∖ B| / |A|. An absent or empty prior set yields a blank fraction. The late mean gives equal weight to each defined transition wholly within the last 300 ticks. The five late windows yield four transitions. The late firing count is the union of IDs across that period.

Compare each window’s top firing frequencies with degree at the preceding tick and again at the final tick. Compute the exact overlap interval under all valid choices at both cutoffs. Mandatory intersections are fixed. If the tied pools share q members and take i and j of them, their common contribution ranges from max(0, i + j − q) through min(i, j). The remaining tied selections can land on mandatory or outside cells of the other ranking. The implementation enumerates feasible counts to obtain both extrema. A rise requires the end minimum to exceed the start maximum. An exhaustive small-population test checks 6,561 ranking pairs. Read `degree_ticks.csv`, `hubs.csv`, `active_departures.csv` and `label_counts.csv` for membership, overlap, exits and per-cell observations.

## Divergence

The reader validates the Germ digest, source and runtime fingerprints, declared session bounds and local graph. It rejects different seeds or birth configurations. For distinct Germs the reader admits only different recognized [runtime fingerprints](field.md) with matched parameters, no external text and the same independently reconstructed sparse birth graph. The output records both fingerprints and `same_germ=false` in that case. Other sources require equal Germ fingerprints. For those with a declared law, the reader recovers the initial graph by reversing edits from a saved checkpoint. That path is retrospective. Recognized samplers initialize the forecast from seed draws.

Read decompressed pulse lines in order, including line terminators. Count a prefix until the first unequal record, then keep reading both journals. Different compression and session division do not change the comparison. The firing comparison uses sets of spike cell IDs, independent of pulse ordering, spike payload and total count. A missing split has a null tick. Unequal lengths compare only shared ticks and issue a warning. Differing trace fields can end the byte prefix even when firing sets agree.

The forecast tracks remaining time to exhaustion in units of ticks. For unit lifetime T and strength s the remaining duration is T√s. A crossing contributes one unit, so n fresh crossings transform remaining duration r into √(r² + nT²). An immediate crossing changes strength. The other two rules accumulate a separate trace. A recorded endpoint firing moves residual trace mass to strength. The trace rule uses the later of the strength and trace deadlines for survival. The strength rule uses only the strength deadline. Each comparison reads the scheduled expirations before applying the current tick’s removals, births, consolidations and arrivals. Forecasts for tick t therefore use events through t−1. The first predicted or observed difference in removal sets is retained, with an explicit mismatch flag if the two disagree.

`removals.csv` identifies each unordered pair, both forecasts, both observations and same-tick re-formation. `extra_removals` is the net count B minus A. Use `actual_a_only` and `actual_b_only` for directional differences. The report also gives the first firing set difference and the cells unique to each branch. Across arbitrary branches a later difference can include changes in earlier activity. The forecast uses each branch’s actual history.

## Comparing trails

The [trails reader](trails.md) records `first_strength_zero.v1`. For the last 300 ticks or the entire shorter recording, count eligible arrivals from walkers born at least T ticks after the link’s birth. The numerator is the subset at or after that lifetime’s first strength exhaustion. A restored link keeps that history. A removal and re-formation reset it. This is a cumulative first-zero measure. An instantaneous strength reading could differ. Availability makes the same split over all eligible link-ticks.

`zero_strength_traffic_share` is `late_after_zero_hops / late_reuse`. The availability share is `late_after_zero_ticks / late_old_link_ticks`. Compare exposes each count and fraction with suffixes `_a` and `_b`, and differences with `_delta` in fractions B minus A. Divide pooled counts after summing across seeds. Empty denominators yield null. Scope, lifetime and definition must agree. Different seeds produce a warning. Older trails packets lack first-zero counts and require reanalysis. Directories verify their report seals. Standalone JSON packets with other filenames can be compared with `--only trails`. A standalone file has no separate proof of origin.

## Checks

Check tie handling, seed agreement, input digests and traffic denominators. Distinguish a byte difference, a spike change and a change of firing cells.

## Same-Germ Nexus controls

For a tapped and untapped recording, launch both from the same saved Germ. Supply their closed recording directories to `python3 -B -m mirum_analysis divergence "$A" "$B" --strict-germ -o "$OUT/paired"`. The direct comparison checks both runtime identities, session bounds, tick order, subscriber positions and every decompressed pulse record. `identical_journals` requires equal lengths and an exact byte match through the final newline. The report also identifies the first different byte record, firing set, spike list, observation list and topology edits. Unequal lengths retain their common prefix.

Mirum rc.2 uses encounter-based structural edits. A direct control comparison reports `forecast_applicable=false` for recordings without a trail lifetime law. The forecast above applies to known or explicitly declared trail sources. A control that reports only start, next tick and runtime identity can still supply the paired journal. Its missing independent closure state is marked in `closure_state_a` or `closure_state_b`.
