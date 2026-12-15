# Link survival and crossing history

The trails instrument consumes the full ordered pulse stream, its session ends and Germ. It recognizes three runtime source digests recorded in `mirum_analysis/trails.py`. For an additional compatible source add a declaration called trail_law.json at the root of a detached recording. Supply the exact source_sha256 from initial_configuration.runtime, an integer unit_lifetime and one of the rule values immediate, strength_or_trace or strength_only. Only use this declaration for the matching square-root decay law with unit starting strength and one unit per physical crossing. Dynamic T calls for its own integration.

Run `python -m mirum_analysis run "$RUN" --only trails -o "$OUT/trails-a"` from the source directory. The full run command discovers these inputs automatically. File integrity checks include the declaration when used.

A lifetime begins at graph creation or a gross addition. Reciprocal pairs count once. The procedure applies expiry before rebirth, endpoint firing before new arrivals, and the same decay to both amounts. Sibling traversals count individually. The journal supplies topology changes and transfers. The instrument checks the amount moved, firing membership, remaining trace at expiry and the strength deadline under strength-only survival. The original immediate control uses the recorded lifetimes. Use [turnover](turnover.md) for an independent comparison against the saved topology.

The first risk count includes each life with a complete initial interval, even if the link has already died. A positive transfer after a first strength zero in the historical rule cannot retroactively change that first zero. A live link at the last tick is right-censored. On a re-formed pair the age and deposits start afresh. The association fraction counts contributions to transferred episodes. Transferred mass is the residual amount that actually moved. No event is created at the end to force resolution.

The last min(300, number of updates) ticks define the late period. Reuse requires a launch at or after that link's birth plus the unit decay lifetime. One older link-tick means one opportunity for a link of this age to carry traffic. Divide fresh crossings by those opportunities, with a null rate when none exist.

For live deposits discarded at link death, the next_endpoint table finds the next actual firing at either endpoint including that tick. Compare the delay with the residual life of the deposit in isolation. A firing on or after its own expiry does not qualify. The measurement describes a timing overlap on the observed trajectory. A retained link could have changed later activity. Reusing the firing time as a causal prediction would require a separate experiment.

Space scales with the live graph, tick totals, firing indices and discarded episodes. The reader rejects incomplete clocks, unrecorded transfer residuals, unsupported sources, inconsistent budgets and early removals. The two-tick regression contrasts a transfer at expiry with one just before it.

## Comparisons

See [turnover and divergence](turnover.md) for paired traffic fractions, numerators and availability denominators. Use the two completed reader outputs to compare first-zero shares. Paired removal forecasts instead take two raw recordings through `divergence`.

```sh
python -m mirum_analysis compare "$OUT/trails-a" "$OUT/trails-b" -o "$OUT/traffic"
```
