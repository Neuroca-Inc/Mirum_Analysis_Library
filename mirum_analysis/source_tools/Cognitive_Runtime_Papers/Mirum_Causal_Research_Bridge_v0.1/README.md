# Mirum causal-density research bridge v0.1

This is a **non-invasive archival audit + research proposal**, built to reuse the earlier cognitive-runtime papers while preserving current VDM Runtime / Mirum organism state. No production runtime, engram, germ, experiment output, or repository file was modified.

Files:

- `RESEARCH_INSTRUMENT_REUSE.md`: measured findings, publication-to-frontier reuse matrix, archival quality issues, and instrumentation boundary.
- `PREREG_PROPOSAL_MIRUM_CDM_001.md`: proposal pending approval, with primary behavior/retention endpoints and controls.
- `audit_causal_package.py`: pure-standard-library, read-only integrity and derived-table audit for the original ZIP.
- `audit_results.json`: actual audit output from the supplied ZIP.
- `TEST_RESULTS.txt`: executed replay, baseline, and tampered-archive negative control results.
- `SHA256SUMS.txt`: archive-internal manifest for this bridge pack.

Run against the original ZIP (no extraction needed):

```bash
python audit_causal_package.py "/path/to/Causal_Density_Dynamics_and_Markov_Entropy_in_Artificial_Cognition_FULL_PACKAGE(1).zip" --json-out fresh_audit.json
```

`Archive integrity: PASS` and `Archived quantitative table checks: PASS` refer specifically to file integrity and checks of precomputed Granger/Markov results. The utility intentionally reports **failed chronological invariants** as findings rather than silently rewriting the original data. The original conditional VAR fits and first-order transition matrices are not rebuilt by this tool or by the published reproduction script.
