#!/usr/bin/env python3
"""Read-only audit of the Lietz Four Independent Complex-Adaptive Signatures archive.

Usage:
    python audit_four_proofs.py /path/to/Four_Independent_Complex-Adaptive_Signatures_Lietz.zip --output AUDIT_RESULTS.json

Reads the analysis package directly without extracting or modifying it.
Uses only the package's archived tables. The original H5 checkpoints are not
in this package; claims involving the raw CSR arrays cannot be rederived here.

Dependencies: numpy, pandas, scipy. No network or runtime access.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import zipfile
from collections import Counter
from pathlib import Path

import numpy as np
import pandas as pd
from scipy import signal


ROOT = "Four_Independent_Complex-Adaptive_Signatures_Lietz/"


def read_member(zf: zipfile.ZipFile, relative: str) -> bytes:
    return zf.read(ROOT + relative)


def table(zf: zipfile.ZipFile, name: str) -> pd.DataFrame:
    raw = io.BytesIO(read_member(zf, "tables/" + name))
    return pd.read_csv(raw, compression="gzip" if name.endswith(".gz") else None)


def power_spectral_exponent(series: np.ndarray, samples_per_nominal_second: float,
                            band_lo: float, band_hi: float) -> float:
    values = np.asarray(series, dtype=np.float64).copy()
    valid = np.isfinite(values)
    if valid.sum() < 2048:
        raise ValueError("Insufficient samples for the archived Welch configuration")
    if not valid.all():
        positions = np.arange(len(values))
        values[~valid] = np.interp(positions[~valid], positions[valid], values[valid])
    frequencies, spectral_power = signal.welch(signal.detrend(values),
                                                fs=samples_per_nominal_second,
                                                nperseg=2048, noverlap=1024)
    fit_band = (frequencies >= band_lo) & (frequencies <= band_hi) & (spectral_power > 0)
    return float(-np.polyfit(np.log10(frequencies[fit_band]),
                             np.log10(spectral_power[fit_band]), 1)[0])


def avalanches(series: np.ndarray, quantile: float) -> dict:
    values = np.asarray(series, dtype=np.float64)
    threshold = float(np.nanquantile(values, quantile))
    # Missing values interrupt an observed burst rather than inventing activity.
    active = np.isfinite(values) & (values > threshold)
    durations: list[int] = []
    sizes: list[float] = []
    duration = 0
    size = 0.0
    for above, value in zip(active, values):
        if above:
            duration += 1
            size += float(value - threshold)
        elif duration:
            durations.append(duration)
            sizes.append(size)
            duration, size = 0, 0.0
    if duration:
        durations.append(duration)
        sizes.append(size)
    dur = np.asarray(durations, dtype=np.float64)
    sz = np.asarray(sizes, dtype=np.float64)
    x_min = float(np.median(sz))
    size_tail = sz[sz >= x_min]
    duration_tail = dur[dur >= 2]
    return {
        "threshold": threshold,
        "n_avalanches": int(len(dur)),
        "max_duration_endo_ticks": int(np.max(dur)) if len(dur) else 0,
        "duration_exponent_min2": float(1 + len(duration_tail) / np.log(duration_tail / 2).sum()),
        "size_exponent_median_min": float(1 + len(size_tail) / np.log(size_tail / x_min).sum()),
    }


def reproduce_package(package: Path) -> dict:
    if not package.is_file():
        raise FileNotFoundError(package)
    with zipfile.ZipFile(package) as zf:
        manifest = json.loads(read_member(zf, "PROVENANCE_manifest.json"))
        invalid = []
        for recorded in manifest["files"]:
            try:
                data = read_member(zf, recorded["path"])
                valid = (len(data) == recorded["size"] and
                         hashlib.sha256(data).hexdigest() == recorded["sha256"])
            except KeyError:
                valid = False
            if not valid:
                invalid.append(recorded["path"])

        ticks = table(zf, "tick_table_full.csv.gz")
        snap = table(zf, "snapshot_metrics.csv")
        archived_rqa = table(zf, "proof1_rqa_metrics_by_threshold.csv")
        archived_psd = table(zf, "proof2_psd_beta_summary.csv")
        archived_avalanche = table(zf, "proof2_avalanche_summary.csv")
        archived_far = table(zf, "proof1_far_recurrence_pairs_jaccard_ge_0p6.csv")
        archived_basin = table(zf, "proof3_bistability_cluster_summary.csv")
        archived_dwell = table(zf, "proof3_bistability_dwell_runs.csv")
        archived_speed = table(zf, "proof4_fisher_speed_hellinger.csv")

        # P1: recurrences in neural identity sets, not weights or action traces.
        hubs = [set(json.loads(a)) for a in snap["top_hubs_json"]]
        count = len(hubs)
        similarities = np.empty((count, count), dtype=np.float64)
        for i in range(count):
            similarities[i, i] = 1.0
            for j in range(i + 1, count):
                intersection = len(hubs[i] & hubs[j])
                union = len(hubs[i] | hubs[j])
                similarities[i, j] = similarities[j, i] = intersection / union
        i_indices, j_indices = np.triu_indices(count, 1)
        separated = (j_indices - i_indices) >= 50
        hits = (similarities[i_indices, j_indices] >= 0.6) & separated
        rr_matrix = similarities >= 0.3
        np.fill_diagonal(rr_matrix, False)
        recurrence_points = int(rr_matrix.sum())
        upper_diagonal_line_lengths = []
        for offset in range(1, count):
            current = 0
            for entry in np.diag(rr_matrix, offset):
                if entry:
                    current += 1
                elif current:
                    upper_diagonal_line_lengths.append(current)
                    current = 0
            if current:
                upper_diagonal_line_lengths.append(current)
        qualifying_upper = sum(x for x in upper_diagonal_line_lengths if x >= 2)
        # Upper triangle contains only half the lines, but the original denominator
        # counts both triangles. Correcting means a factor of two in DET.
        reconstructed_stored_det = float(qualifying_upper / recurrence_points)
        symmetric_det = float(2 * qualifying_upper / recurrence_points)
        rqa_row = archived_rqa.loc[np.isclose(archived_rqa.theta, 0.3)].iloc[0]
        p1 = {
            "mean_off_diagonal_jaccard": float(similarities[i_indices, j_indices].mean()),
            "mean_consecutive_jaccard": float(np.diag(similarities, 1).mean()),
            "max_off_diagonal_jaccard": float(similarities[i_indices, j_indices].max()),
            "far_recurrence_count": int(hits.sum()),
            "archived_far_recurrence_count": len(archived_far),
            "max_far_separation_endo_ticks": int((j_indices[hits] - i_indices[hits]).max() * 60),
            "rr_threshold_0_3": float(recurrence_points / (count * count - count)),
            "archived_det_0_3": float(rqa_row.det),
            "reproduced_original_upper_only_det_0_3": reconstructed_stored_det,
            "corrected_symmetric_det_0_3": symmetric_det,
        }

        # Rebuild original cluster membership solely from archived dwell labels.
        membership = np.full(count, -1, dtype=np.int64)
        for item in archived_dwell.itertuples(index=False):
            mask = (snap.tick >= item.start_tick) & (snap.tick <= item.end_tick)
            membership[mask.to_numpy()] = item.cluster
        if np.any(membership == -1):
            raise ValueError("Archived P3 dwell labels leave snapshots unassigned")
        same_basin = membership[i_indices] == membership[j_indices]
        p1["far_hits_within_same_basin"] = int(np.count_nonzero(hits & same_basin))
        p1["far_hits_across_basins"] = int(np.count_nonzero(hits & ~same_basin))
        p1["mean_long_lag_jaccard_same_basin"] = float(similarities[i_indices, j_indices][separated & same_basin].mean())
        p1["mean_long_lag_jaccard_cross_basin"] = float(similarities[i_indices, j_indices][separated & ~same_basin].mean())

        # P2: PSD slopes replicate exactly. Avalanche counts are recomputed with
        # fully visible threshold and missing-value rules, and the differences retained.
        p2 = {}
        for metric in archived_psd.metric:
            row = archived_psd[archived_psd.metric == metric].iloc[0]
            samples = ticks.loc[ticks.t >= row.t_start, metric].to_numpy()
            exponent = power_spectral_exponent(samples, 10.0, float(row.fmin), float(row.fmax))
            p2[metric] = {
                "recomputed_beta": exponent,
                "archived_beta": float(row.beta),
                "difference": float(exponent - row.beta),
            }
            matching = archived_avalanche[archived_avalanche.metric == metric]
            if len(matching):
                ar = matching.iloc[0]
                result = avalanches(samples, float(ar["quantile"]))
                result["archived_n_avalanches"] = int(ar.n_avalanches)
                result["archived_alpha_duration"] = float(ar.alpha_duration_xmin2)
                result["archived_alpha_size"] = float(ar.alpha_size_xmin_median)
                p2[metric]["avalanches"] = result

        # P3: report published cluster values, not refit a different mixture model.
        # The minimum-subtraction in 01_compute_snapshot_metrics.py matters:
        # Gini(x - min(x)) = Gini(x) * mean(x)/(mean(x)-min(x)) for x >= 0.
        # Hypothesized minimum degrees 6, 9 reconcile the separate later report;
        # without H5 these minima remain unverified.
        p3 = {
            "basin_summary": archived_basin.to_dict("records"),
            "dwell_runs": archived_dwell.to_dict("records"),
            "n_transitions": int(len(archived_dwell) - 1),
            "gini_definition": "The archived snapshot script subtracts each snapshot's minimum degree before computing Gini.",
            "minimum_degree_hypothesis": [],
        }
        for basin, hypothesized_minimum in [(0, 6), (1, 9)]:
            inside = snap.loc[membership == basin]
            adjusted = inside.gini_out_degree * (inside.mean_out_degree - hypothesized_minimum) / inside.mean_out_degree
            p3["minimum_degree_hypothesis"].append({
                "basin": basin,
                "hypothesized_minimum_degree": hypothesized_minimum,
                "implied_standard_gini_mean": float(adjusted.mean()),
                "status": "algebraic reconciliation only; minimum degrees require raw-H5 verification",
            })

        # P4: audit exact Hellinger series and unnormalized totals.
        masses = [np.asarray(json.loads(raw), dtype=np.float64)
                  for raw in snap.territory_masses_json]
        if len(set(map(len, masses))) != 1:
            raise ValueError("Inconsistent territory vector dimension")
        mass_mat = np.vstack(masses)
        total_mass = mass_mat.sum(axis=1)
        fractions = mass_mat / total_mass[:, None]
        delta = np.sqrt(0.5 * np.sum((np.sqrt(fractions[1:]) - np.sqrt(fractions[:-1])) ** 2, axis=1))
        stored = archived_speed.hellinger_speed.to_numpy()
        if len(delta) != len(stored):
            raise ValueError("Wrong Hellinger series length")
        part = len(delta) // 5
        mass_change = np.abs(np.diff(mass_mat, axis=0)).sum(axis=1)
        total_part = len(total_mass) // 5
        p4 = {
            "n_territories": int(mass_mat.shape[1]),
            "n_pairwise_distances": len(delta),
            "max_error_vs_archived_table": float(np.max(np.abs(delta - stored))),
            "first_fifth_median_hellinger": float(np.median(delta[:part])),
            "last_fifth_median_hellinger": float(np.median(delta[-part:])),
            "relative_relaxation_ratio": float(np.median(delta[:part]) / np.median(delta[-part:])),
            "second_fifth_vs_last_ratio": float(np.median(delta[part:2*part]) / np.median(delta[-part:])),
            "first_fifth_median_absolute_mass_change_L1": float(np.median(mass_change[:part])),
            "last_fifth_median_absolute_mass_change_L1": float(np.median(mass_change[-part:])),
            "first_fifth_median_total_mass": float(np.median(total_mass[:total_part])),
            "last_fifth_median_total_mass": float(np.median(total_mass[-total_part:])),
            "total_mass_growth_median_ratio": float(np.median(total_mass[-total_part:]) / np.median(total_mass[:total_part])),
            "first_mass_fractions": fractions[0].tolist(),
            "last_mass_fractions": fractions[-1].tolist(),
        }

        snapshots_gaps = snap.tick.diff().fillna(0)
        missing_snapshot_after = snap.loc[snapshots_gaps > 60, "tick"].tolist()
        return {
            "metadata": {
                "source_zip_name": package.name,
                "source_zip_sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
                "manifest_files": len(manifest["files"]),
                "manifest_mismatches": invalid,
                "telemetry_ticks": int(len(ticks)),
                "telemetry_endogenous_span": [int(ticks.t.min()), int(ticks.t.max())],
                "telemetry_channels": len(ticks.columns),
                "telemetry_missing_firing_var_ticks": int(ticks.firing_var.isna().sum()),
                "snapshot_count": int(count),
                "snapshot_span": [int(snap.tick.min()), int(snap.tick.max())],
                "snapshot_missing_cadence_after_endo_tick": missing_snapshot_after,
                "node_counts": [int(x) for x in snap.N.unique()],
                "full_h5_checkpoints_in_zip": False,
            },
            "P1": p1,
            "P2": p2,
            "P3": p3,
            "P4": p4,
            "assertions": {
                "integrity_manifest_pass": not invalid,
                "p1_far_recurrences_match_archive": int(hits.sum()) == len(archived_far),
                "p1_original_det_reproduced": abs(reconstructed_stored_det - float(rqa_row.det)) < 1e-12,
                "p1_det_definitional_adjustment_required": abs(symmetric_det - reconstructed_stored_det) > 1e-12,
                "p2_psd_exact_archive_match": all(abs(item["difference"]) < 1e-12 for item in p2.values()),
                "p2_avalanche_counts_exact_archive_match": all(item["avalanches"]["n_avalanches"] == item["avalanches"]["archived_n_avalanches"] for item in p2.values() if "avalanches" in item),
                "p4_hellinger_table_exact_match": p4["max_error_vs_archived_table"] < 1e-12,
            },
            "limits": [
                "Historical observational telemetry, not an action-outcome learning experiment.",
                "Original H5 checkpoints and original event JSONL slices are not present.",
                "Snapshot degree Gini uses a minimum-subtraction transform; verify minimum degrees before combining with other studies.",
                "Normalized territory-mass relaxation is not synonymous with retained learning or decreasing absolute plasticity.",
                "Nominal 10-Hz conversion is historical provenance; do not use an external clock as the organism's internal phase coordinate.",
            ],
        }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("package", type=Path, help="Historical Four Proofs ZIP")
    parser.add_argument("--output", type=Path, help="Optional JSON output path; stdout still shows summary")
    args = parser.parse_args()
    result = reproduce_package(args.package)
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    print("Manifest:", len(result["metadata"]["manifest_mismatches"]), "mismatches")
    print("P1: far recurrences", result["P1"]["far_recurrence_count"],
          "| corrected DET", round(result["P1"]["corrected_symmetric_det_0_3"], 6))
    print("P2: firing_var beta", round(result["P2"]["firing_var"]["recomputed_beta"], 6))
    print("P3: structural regime transitions", result["P3"]["n_transitions"])
    print("P4: Hellinger relaxation ratio", round(result["P4"]["relative_relaxation_ratio"], 6),
          "| absolute early/late mass changes",
          round(result["P4"]["first_fifth_median_absolute_mass_change_L1"], 3),
          round(result["P4"]["last_fifth_median_absolute_mass_change_L1"], 3))
    for k, v in result["assertions"].items():
        print(f"CHECK {k}: {'PASS' if v else 'MISMATCH'}")


if __name__ == "__main__":
    main()
