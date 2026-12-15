#!/usr/bin/env python3
"""Read-only archive validator for the 2026 Causal Density / Markov Entropy paper.

Uses Python's standard library. Does not edit runtime or archive data.
The audit confirms archived derived quantities, not independent refitting of
conditional VAR models or Markov transition matrices from event logs.
"""
from __future__ import annotations

import argparse
import collections
import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path
from typing import Any
import zipfile


def rows(z: zipfile.ZipFile, name: str) -> list[dict[str, str]]:
    csv.field_size_limit(min(sys.maxsize, 2**31 - 1))
    with z.open(name) as binary:
        with io.TextIOWrapper(binary, encoding="utf-8-sig", newline="") as stream:
            return list(csv.DictReader(stream))


def float_matrix(z: zipfile.ZipFile, name: str) -> tuple[list[str], list[str], list[list[float]]]:
    data = rows(z, name)
    if not data:
        raise ValueError(f"Matrix is empty: {name}")
    first = next(iter(data[0]))
    labels = list(data[0].keys())[1:]
    if len(data) != len(labels):
        raise ValueError(f"Expected square matrix: {name}")
    names = [r[first] for r in data]
    if names != labels:
        raise ValueError(f"Matrix source/target labels do not align: {name}")
    return names, labels, [[float(r[k]) if r[k].strip() else float("nan") for k in labels] for r in data]


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def scan_archive(path: Path, alpha: float = 0.01) -> dict[str, Any]:
    out: dict[str, Any] = {"input_zip": str(path), "alpha": alpha, "checks": {}, "observations": {}, "warnings": []}
    chk = out["checks"]
    obs = out["observations"]
    warnings = out["warnings"]

    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        if any(n.startswith("/") or ".." in Path(n).parts for n in names):
            raise ValueError("Unsafe archive entry")
        matches = [n for n in names if n.endswith("/PROVENANCE_manifest.json")]
        if len(matches) != 1:
            raise ValueError("Expected exactly one package provenance manifest")
        manifest_name = matches[0]
        prefix = manifest_name[:-len("PROVENANCE_manifest.json")]
        mf = json.loads(z.read(manifest_name))
        present = {n[len(prefix):] for n in names if n.startswith(prefix) and not n.endswith("/") and n != manifest_name}
        tracked = {r["path"]: r for r in mf["files"]}
        mismatches = []
        for name, record in tracked.items():
            if name not in present:
                mismatches.append(f"missing:{name}")
                continue
            payload = z.read(prefix + name)
            if len(payload) != record["size"] or sha256_bytes(payload) != record["sha256"]:
                mismatches.append(f"mismatch:{name}")
        untracked = sorted(present - set(tracked))
        chk["manifest_complete_and_hashes_match"] = not mismatches and not untracked and len(tracked) == mf["file_count"]
        chk["zip_crc_valid"] = z.testzip() is None
        obs["manifest"] = {"tracked_files": len(tracked), "untracked_files": untracked, "mismatches": mismatches,
                           "archive_sha256": sha256_bytes(path.read_bytes()), "manifest_tree_hash_recorded": mf.get("tree_hash")}

        ticks_file = prefix + "tables/ticks/unified_tick_table.csv"
        tick_rows = rows(z, ticks_file)
        tick_counts: collections.Counter[int] = collections.Counter()
        inversions = 0
        backwards_timestamp = 0
        largest_timestamp_reversal = 0.0
        prior_tick = prior_timestamp = None
        large_text_flags = 0
        duplicate_tick_ids = []
        bad_tick_index = 0
        for rowno, r in enumerate(tick_rows):
            tick = int(r["t"])
            timestamp = float(r["ts"])
            tick_counts[tick] += 1
            if prior_tick is not None and tick < prior_tick:
                inversions += 1
            if prior_timestamp is not None and timestamp < prior_timestamp:
                backwards_timestamp += 1
                largest_timestamp_reversal = max(largest_timestamp_reversal, prior_timestamp - timestamp)
            if int(r["tick_idx"]) != rowno:
                bad_tick_index += 1
            try:
                if float(r["has_text"]) not in (0.0, 1.0):
                    large_text_flags += 1
            except (ValueError, KeyError):
                pass
            prior_tick, prior_timestamp = tick, timestamp
        duplicate_tick_ids = sorted(t for t, n in tick_counts.items() if n > 1)
        obs["tick_table"] = {
            "rows": len(tick_rows), "unique_ticks": len(tick_counts),
            "duplicated_tick_ids": len(duplicate_tick_ids),
            "duplicate_tick_range": [min(duplicate_tick_ids), max(duplicate_tick_ids)] if duplicate_tick_ids else None,
            "tick_id_reversals": inversions, "exo_timestamp_reversals": backwards_timestamp,
            "max_exo_timestamp_reversal_seconds": round(largest_timestamp_reversal, 6),
            "nonbinary_has_text_rows": large_text_flags, "nonsequential_tick_idx_rows": bad_tick_index,
        }
        chk["tick_index_sequential"] = bad_tick_index == 0
        chk["one_row_per_endo_tick"] = not duplicate_tick_ids
        chk["exo_timestamp_monotonic"] = backwards_timestamp == 0
        if duplicate_tick_ids:
            warnings.append("The supplied table has multiple distinct records for some endogenous tick IDs. Do not silently deduplicate it.")
        if backwards_timestamp:
            warnings.append("Archived exogenous provenance timestamps reverse within part of the tick table. Do not interpret as endogenous causal timing.")
        if large_text_flags:
            warnings.append("Field 'has_text' is not binary; it must not be interpreted as a Boolean without normalization and provenance.")

        win_path = prefix + "tables/tc_dtc_o/window_TC_DTC_O.csv"
        epoch_windows: dict[str, list[int]] = collections.defaultdict(list)
        for r in rows(z, win_path):
            epoch_windows[r["epoch"]].append(int(r["tick_center"]))
        obs["epoch_window_counts"] = {epoch: {"windows": len(v), "first_tick_center": min(v), "last_tick_center": max(v)}
                                      for epoch, v in epoch_windows.items()}
        warnings.append("Epoch-label windows have different lengths. A p-value-based causal-density comparison can have unequal statistical power.")

        cd_rows = rows(z, prefix + "tables/granger/granger_fast_causal_density_by_epoch.csv")
        epochs = [r["epoch"] for r in cd_rows]
        sig_sets: list[set[tuple[str, str]]] = []
        observations_by_epoch = {}
        granger_good = True
        for r in cd_rows:
            epoch = r["epoch"]
            src, tgt, pvals = float_matrix(z, prefix + f"tables/granger/granger_fast_pvals_{epoch}.csv")
            src_sig, tgt_sig, sig = float_matrix(z, prefix + f"tables/granger/granger_fast_sig_{epoch}.csv")
            if src != src_sig or tgt != tgt_sig:
                raise ValueError(f"Granger label mismatch in {epoch}")
            total = len(src) * (len(src) - 1)
            pcount = 0
            scount = 0
            pvsig_diff = 0
            edges = set()
            for i, s in enumerate(src):
                for j, target in enumerate(tgt):
                    if i == j:
                        continue
                    predictive = pvals[i][j] < alpha
                    significant = sig[i][j] == 1
                    pcount += int(predictive)
                    scount += int(significant)
                    pvsig_diff += int(predictive != significant)
                    if significant:
                        edges.add((s, target))
            sig_sets.append(edges)
            archived_density = float(r["causal_density_alpha0.01"])
            recalculated = pcount / total
            rowgood = pvsig_diff == 0 and abs(archived_density - recalculated) < 1e-8
            granger_good = granger_good and rowgood
            observations_by_epoch[epoch] = {"channels": src, "directed_pairs": total, "significant_edges": scount,
                                            "density_from_pvalues": recalculated, "density_recorded": archived_density,
                                            "pval_significance_mismatches": pvsig_diff,
                                            "lag_updates_recorded": int(r["lag_p"])}
        chk["granger_report_matches_pvalues_and_significance"] = granger_good
        obs["granger"] = observations_by_epoch
        obs["granger_common_directed_edges"] = sorted([f"{a} -> {b}" for a, b in set.intersection(*sig_sets)]) if sig_sets else []

        ms_rows = rows(z, prefix + "tables/macro_state/macro_state_markov_entropy_metrics.csv")
        markov_good = True
        markov_by_epoch = {}
        for r in ms_rows:
            epoch = r["epoch"]
            pi_rows = rows(z, prefix + f"tables/macro_state/macro_state_stationary_{epoch}.csv")
            vals = [float(row["pi"]) for row in pi_rows]
            ent = -sum(v * math.log2(v) for v in vals if v > 0)
            recorded = float(r["H_stationary_bits"])
            eff = 2 ** ent
            consistent = abs(ent - recorded) < 1e-8 and abs(eff - float(r["eff_states"])) < 1e-8 and abs(sum(vals) - 1.0) < 1e-8
            markov_good = markov_good and consistent
            markov_by_epoch[epoch] = {"states": len(pi_rows), "stationary_entropy_bits_recomputed": ent,
                                       "stationary_entropy_bits_recorded": recorded,
                                       "entropy_rate_bits_per_update_recorded": float(r["H_rate_bits"]),
                                       "effective_states_recomputed": eff,
                                       "dominant_state": max(pi_rows, key=lambda x: float(x["pi"]))["state"],
                                       "dominant_probability": max(vals)}
        obs["markov"] = markov_by_epoch
        chk["stationary_entropy_recomputes_from_pi"] = markov_good
        chk["markov_transition_matrices_present"] = any("transition_matrix" in n.lower() and "macro" in n.lower() for n in names)
        if not chk["markov_transition_matrices_present"]:
            warnings.append("Stationary entropy can be independently checked; entropy rate cannot be recalculated without the original transition matrices or full macrostate classification rule.")

        source = z.read(prefix + "scripts/reproduce_paper_artifacts.py").decode("utf-8")
        chk["native_reproduction_prerequisite_present"] = any(
            n.endswith("/upstream_packages/tables.zip") or n.endswith("/tables.zip") for n in names)
        obs["reproduction"] = {"script_requires_tables_zip": 'required=True' in source and '--tables_zip' in source,
                                "source_includes_tables_directory": any(n.startswith(prefix + "tables/") for n in names),
                                "native_input_tables_zip_available": chk["native_reproduction_prerequisite_present"]}
        if not chk["native_reproduction_prerequisite_present"]:
            warnings.append("Script requires an absent tables.zip. Reconstruct it from the supplied tables/ directory to replay figures; no original archive files need editing.")
        warnings.append("The included script regenerates figures/summary tables from precomputed Granger and Markov results, not the original VAR estimates or macrostate assignments from the raw tick table.")

    out["integrity_pass"] = bool(chk["manifest_complete_and_hashes_match"] and chk["zip_crc_valid"])
    out["derived_tables_pass"] = bool(chk["granger_report_matches_pvalues_and_significance"] and chk["stationary_entropy_recomputes_from_pi"])
    out["overall_audit_pass"] = out["integrity_pass"] and out["derived_tables_pass"]
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("package_zip", type=Path, help="Original paper FULL_PACKAGE ZIP")
    ap.add_argument("--json-out", type=Path, help="Optional output path for machine-readable audit")
    args = ap.parse_args()
    result = scan_archive(args.package_zip)
    if args.json_out:
        args.json_out.parent.mkdir(parents=True, exist_ok=True)
        args.json_out.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Archive integrity:", "PASS" if result["integrity_pass"] else "FAIL")
    print("Archived quantitative table checks:", "PASS" if result["derived_tables_pass"] else "FAIL")
    print("Tick table:", result["observations"]["tick_table"])
    for name, item in result["observations"]["granger"].items():
        print(f"{name}: {item['significant_edges']}/{item['directed_pairs']} Granger edges")
    for name, item in result["observations"]["markov"].items():
        print(f"{name}: H(pi) = {item['stationary_entropy_bits_recomputed']:.6f} bits")
    for warning in result["warnings"]:
        print("NOTE:", warning)
    return 0 if result["overall_audit_pass"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
