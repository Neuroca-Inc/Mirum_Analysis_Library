# Mirum: Four Proofs Historical Audit and Sensorimotor Transfer

This deliverable examines the February 2026 complex-adaptive analysis archive **without changing** the organism or VDM Runtime.

## Files

- `REVIEW_AND_TRANSFER.md`: source-based findings, exact recomputations, measurement-definition corrections, and present-day sensorimotor transfer.
- `PROPOSED_PREREG.md`: **proposal only**, not an approved intervention or runtime change.
- `audit_four_proofs.py`: complete read-only audit tool (Python + NumPy, pandas, SciPy).
- `AUDIT_RESULTS.json`: the audit result for the uploaded historical archive.
- `SHA256SUMS.txt`: this deliverable's file-hash ledger.

## Re-run on a machine with the historical source ZIP

```bash
python -m pip install numpy pandas scipy
python audit_four_proofs.py "/path/to/Four_Independent_Complex-Adaptive_Signatures_Lietz(1).zip" --output audit_regenerated.json
```

No network access, database, current organism, runtime source, or H5 files are needed for this audit. Note that **original H5 is not included** in the reviewed archive; the script verifies and reanalyzes the archived per-snapshot tables, not the original CSR topology.

### Audit status

Historical SHA-256 integrity **PASS** (32/32). P1 Jaccard and P4 Hellinger results **match archived outputs**. P2 PSD slopes **match archived outputs**. The original P1 RQA determinism uses only the upper triangle in the numerator; see the correction in the review. The P2 avalanche summary differs slightly from the supplied tables/scripts; this mismatch is intentionally reported and not hidden.
