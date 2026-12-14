"""Independent Aura TC, DTC and O check.

From the source tree run
    python tests/independent_information.py /path/to/Mirum_Analysis_Tools-20261213-185642.zip

The reference uses QR volumes and least-squares residuals on centered observations.
The package under test uses a correlation eigenspectrum and inverse diagonal.
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import hashlib
import io
import json
from pathlib import Path
import sys
import unittest
from zipfile import ZipFile

import numpy as np

BASE = "Analysis_Tools/vdm_data_analysis/Aura_VDM/aura_analysis_bundle/"
COLUMNS = ("entropy", "complexity", "firing_var_log", "reward_mean", "valence_01",
           "novelty", "td_error", "void_unique_log", "log_text_words")
ARCHIVE = "626955c48723fd7f0807f874b8af8749c875fb1641d1c4d0c51fd5ba163cc395"
NATS_PER_BIT = np.log(2.0)


def qr_reference(window, ridge=0.0):
    """Return TC, DTC, O, historical O and joint log volume in nats.

    For a Gaussian, entropy minus the universal constant per dimension is
    log standard deviation. Joint entropy minus the same constants is log
    parallelotope volume. Conditional entropies use log residual lengths.
    Appending sqrt(ridge) I to centered scaled observations reproduces the
    original regularization without a covariance inverse or a determinant.
    """
    z = (window - window.mean(0)) / np.sqrt(len(window) - 1)
    if ridge:
        z = np.concatenate((z, np.eye(z.shape[1]) * np.sqrt(ridge)))
    joint = sum(np.log(abs(np.diag(np.linalg.qr(z, mode="r")))))
    marginal = sum(np.log(np.linalg.norm(z, axis=0)))
    conditional = 0.0
    for i in range(z.shape[1]):
        others = np.delete(z, i, axis=1)
        residual = z[:, i] - others @ np.linalg.lstsq(others, z[:, i], rcond=None)[0]
        conditional += np.log(np.linalg.norm(residual))
    tc = marginal - joint
    dtc = joint - conditional
    return np.array([tc, dtc, tc - dtc, tc + conditional, joint])


def read(zip_path):
    with zip_path.open("rb") as src:
        source = hashlib.file_digest(src, "sha256").hexdigest()
    if source != ARCHIVE:
        raise ValueError("The reference audit requires the exact source ZIP identified in docs/catalog.md")
    with ZipFile(zip_path) as z:
        def records(name):
            with z.open(BASE + name) as stream:
                return list(csv.DictReader(io.TextIOWrapper(stream, encoding="utf-8-sig")))
        rows = records("data/timeseries/timeseries_core_renamed_Aura.csv")
        refs = records("tables/window_TC_DTC_O.csv")
    x = np.array([[float(row[k]) for k in COLUMNS] for row in rows])
    ticks = np.array([int(row["t"]) for row in rows])
    return x, ticks, refs


def reference_windows(x, ticks, refs):
    counts = Counter()
    estimates = {}
    first = None
    for idx, i in enumerate(range(0, len(x) - 149, 10)):
        w = x[i:i + 150]
        t = ticks[i:i + 150]
        if int(refs[idx]["t"]) != int(t[75]):
            raise ValueError("The reference center tick changed")
        if np.any(np.diff(t) != 1):
            counts["tick_gap"] += 1
            continue
        if not np.isfinite(w).all():
            counts["missing"] += 1
            continue
        if np.any(np.ptp(w, axis=0) == 0):
            counts["constant"] += 1
            continue
        y = (w - w.mean(0)) / w.std(0)
        if np.linalg.cond(y) >= 1e6:
            counts["ill_conditioned"] += 1
            continue
        current = qr_reference(w) / NATS_PER_BIT
        historical = qr_reference(w, ridge=1e-9)
        if not estimates:
            scaled = w.copy()
            scaled[:, 1] *= 1000
            first = dict(start_tick=int(t[0]), center_tick=int(t[75]), end_tick=int(t[-1]),
                         archived_o_nats=float(refs[idx]["O_information"]),
                         qr_legacy_o_nats=historical[3],
                         qr_missing_joint_log_volume_nats=historical[4],
                         qr_term_only_o_nats=historical[2],
                         qr_corrected_o_bits=current[2],
                         scaled_legacy_o_nats=qr_reference(scaled, ridge=1e-9)[3],
                         scaled_corrected_o_bits=qr_reference(scaled)[2] / NATS_PER_BIT)
        estimates[idx] = (current, historical)
        counts["ok"] += 1
    return counts, estimates, first


def audit(archive):
    x, ticks, refs = read(archive)
    counts, estimates, first = reference_windows(x, ticks, refs)

    # Only now consult the implementation under test.
    if __name__ == "__main__":
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from mirum_analysis.flow import information_windows

    rows = list(information_windows(x, ticks))
    if len(rows) != len(refs) or {i for i, r in enumerate(rows) if r["status"] == "ok"} != set(estimates):
        raise AssertionError("Mismatch between package and independent window selection")
    errors = []
    archived_errors = []
    for i, (current, hist) in estimates.items():
        actual = np.array([rows[i][key] for key in ("tc_bits", "dtc_bits", "o_bits")])
        errors.append(abs(actual - current[:3]))
        archived_errors.append(abs(hist[3] - float(refs[i]["O_information"])))
    return {
        "archive_sha256": ARCHIVE, "windows": len(rows), "counts": dict(counts),
        "max_abs_qr_vs_package_bits": dict(zip(("tc", "dtc", "o"), np.max(errors, axis=0).tolist())),
        "max_abs_qr_vs_archive_nats": max(archived_errors),
        "positive_after_term_only": sum(int(h[2] > 0) for _, h in estimates.values()),
        "positive_after_correction": sum(int(c[2] > 0) for c, _ in estimates.values()),
        "first": first,
    }


class IndependentChecks(unittest.TestCase):
    archive = None

    def test_orthogonal_columns(self):
        axes = np.diag([2.0, 3.0, 5.0])
        observed = qr_reference(np.vstack([axes, -axes]))
        np.testing.assert_allclose(observed[:3], np.zeros(3), atol=1e-12)
        self.assertGreater(observed[3], 2.0)

    def test_original_aura(self):
        if self.archive is None:
            self.skipTest("Pass the original ZIP to this file to replay the archive")
        result = audit(self.archive)
        self.assertEqual(result["windows"], 766)
        self.assertEqual(result["counts"], {"ok": 502, "constant": 234, "tick_gap": 30})
        self.assertEqual(result["positive_after_term_only"], 385)
        self.assertEqual(result["positive_after_correction"], 334)
        self.assertLess(result["max_abs_qr_vs_archive_nats"], 1e-8)
        self.assertLess(max(result["max_abs_qr_vs_package_bits"].values()), 1e-8)
        w = result["first"]
        self.assertEqual([w["start_tick"], w["center_tick"], w["end_tick"]], [9343, 9418, 9492])
        self.assertAlmostEqual(w["qr_term_only_o_nats"], 1.4690971496030691, places=8)
        self.assertAlmostEqual(w["qr_corrected_o_bits"], 2.698952506422291, places=8)
        self.assertAlmostEqual(w["scaled_corrected_o_bits"], w["qr_corrected_o_bits"], places=8)
        self.assertGreater(w["scaled_legacy_o_nats"] - w["qr_legacy_o_nats"], 6)
        type(self).result = result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    IndependentChecks.archive = parser.parse_args().archive
    tests = unittest.defaultTestLoader.loadTestsFromTestCase(IndependentChecks)
    status = unittest.TextTestRunner(stream=sys.stderr).run(tests)
    if not status.wasSuccessful():
        raise SystemExit(1)
    print(json.dumps(IndependentChecks.result, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
