"""Reproduce the VDM information audit directly from four original archive members."""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import gzip
import hashlib
import io
import json
from pathlib import Path
import zipfile

import numpy as np

from .flow import gaussian_information, information_windows, transfer_entropy

_BASE = "Analysis_Tools/vdm_data_analysis/"
_GOAL = _BASE + "bundles/vdm_leadtime_macrogoal_te_v1/"
_AURA = _BASE + "Aura_VDM/aura_analysis_bundle/"
_FILES = {
    "goal_ticks": (_GOAL + "inputs/tick_table_1k.csv.gz",
                   "b0585c82d6b1e0761bbce31655831fd4c13b4dc94d9699fcf4a4048e0dd6f6d2"),
    "goal_results": (_GOAL + "tables/macrostate_te_lag_sweep_key_pairs.csv",
                     "6e6d86c96b30a6e8b66f8c477fb348962c71180826194286e3e539f62dd01b56"),
    "aura_ticks": (_AURA + "data/timeseries/timeseries_core_renamed_Aura.csv",
                   "6aa573130277ea2ef68c735ac8bc8d1a5c5a4c3809ca4cfa4a9674506cee673b"),
    "aura_results": (_AURA + "tables/window_TC_DTC_O.csv",
                     "4a7428d2c3bd3a56dd892124d0c362294eb6ab2f1c80a3ab3ab53e2bcbf50ec0"),
}
_AURA_COLUMNS = ("entropy", "complexity", "firing_var_log", "reward_mean",
                 "valence_01", "novelty", "td_error", "void_unique_log", "log_text_words")


def _records(z, key):
    name, digest = _FILES[key]
    if z.namelist().count(name) != 1 or z.getinfo(name).file_size > 10_000_000:
        raise ValueError(f"Missing, duplicate or unexpected source member: {name}")
    data = z.read(name)
    if hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Original bytes changed for {name}")
    stream = io.BytesIO(data)
    if name.endswith(".gz"):
        stream = gzip.GzipFile(fileobj=stream)
    with io.TextIOWrapper(stream, encoding="utf-8-sig", newline="") as handle:
        yield from csv.DictReader(handle)


def _te(z):
    refs = list(_records(z, "goal_results"))
    columns = {r[k] for r in refs for k in ("x", "y")} | {"macrostate", "t"}
    series = {key: [] for key in columns}
    for r in _records(z, "goal_ticks"):
        for key in columns:
            series[key].append(float(r[key]))
    if not np.all(np.diff(series["t"]) == 1):
        raise ValueError("Unexpected gap in the original TE run")
    vectors = {k: np.asarray(vals) for k, vals in series.items()}
    errors, counts = [], []
    for r in refs:
        out = transfer_entropy(vectors[r["x"]], vectors[r["y"]], bins=8, lag=1 + int(r["lag"]),
                               state=vectors["macrostate"], level=int(r["macrostate"]))
        errors.append(abs(out["te_bits"] - float(r["te_bits"])))
        counts.append(abs(out["n_pairs"] - int(r["n_pairs"])))
    if max(errors) > 1e-11 or max(counts):
        raise ValueError(f"Unexpected TE replay discrepancy: {max(errors)} bits, count {max(counts)}")
    return dict(ticks=len(series["t"]), comparisons=len(refs),
                max_count_error=max(counts), max_te_error_bits=max(errors))


def _legacy(window):
    # Same covariance ridge and natural logs for the controlled term comparison.
    n = window.shape[1]
    cov = np.cov(window, rowvar=False) + np.eye(n) * 1e-9
    logdet = np.linalg.slogdet(cov)[1]
    tc = 0.5 * (np.log(np.diag(cov)).sum() - logdet)
    historical_dtc = 0.5 * sum(np.linalg.slogdet(
        np.delete(np.delete(cov, i, axis=0), i, axis=1))[1] - logdet for i in range(n))
    prior = float(tc - historical_dtc)
    return prior, float(prior - 0.5 * logdet)


def _aura(z):
    data = list(_records(z, "aura_ticks"))
    refs = list(_records(z, "aura_results"))
    ticks = [int(r["t"]) for r in data]
    x = np.array([[float(r[c]) for c in _AURA_COLUMNS] for r in data])
    outputs = list(information_windows(x, ticks))
    counts = Counter(row["status"] for row in outputs)
    # A single, fixed second panel identifies selection by constant text counts.
    # Never remove a different channel at each window to force invertibility.
    reduced = list(information_windows(x[:, :-1], ticks))
    regular = [r for r in reduced if r["status"] == "ok"]
    recovered = [r for r, p in zip(reduced, outputs)
                 if r["status"] == "ok" and p["status"] == "constant_or_singular"]
    constant = Counter()
    minor_errors = []
    if len(outputs) != len(refs):
        raise ValueError("Window count changed")
    errors, fixed_term, corrected = [], [], []
    for i, (out, r) in enumerate(zip(outputs, refs)):
        if out["center_tick"] != int(r["t"]):
            raise ValueError("Window centers differ")
        prior, term_only = _legacy(x[i*10:i*10+150])
        errors.append(abs(prior - float(r["O_information"])))
        window = x[i*10:i*10+150]
        if out["status"] == "constant_or_singular":
            for index in np.flatnonzero(np.ptp(window, axis=0) == 0):
                constant[_AURA_COLUMNS[index]] += 1
        if out["status"] == "ok":
            # Independent determinant identity using explicit principal minors.
            corr = np.corrcoef(window, rowvar=False)
            joint = np.linalg.slogdet(corr)[1]
            summed = sum(np.linalg.slogdet(np.delete(np.delete(corr, j, 0), j, 1))[1]
                         for j in range(corr.shape[0]))
            check = ((corr.shape[0] - 2) * joint - summed) / (2 * np.log(2))
            minor_errors.append(float(abs(check - out["o_bits"])))
            corrected.append(out["o_bits"])
            fixed_term.append(term_only)
    if max(errors) > 1e-6:
        raise ValueError(f"Unexpected archive replay discrepancy: {max(errors)} nats")
    scaled = x[:150].copy()
    scaled[:, 1] *= 1000
    return dict(
        ticks=len(x), windows=len(outputs), status=dict(counts),
        historical_negative=sum(float(r["O_information"]) < 0 for r in refs),
        historical_max_abs_error_nats=max(errors),
        estimable_positive_after_term_only=sum(v > 0 for v in fixed_term),
        estimable_negative_after_term_only=sum(v < 0 for v in fixed_term),
        estimable_positive=sum(v > 0 for v in corrected),
        estimable_negative=sum(v < 0 for v in corrected),
        max_minor_check_error_bits=max(minor_errors),
        min_abs_estimable_o_bits=min(map(abs, corrected)),
        constant_columns=dict(constant),
        sensitivity_without_log_text_words=dict(
            eligible=len(regular),
            positive=sum(r["o_bits"] > 0 for r in regular),
            negative=sum(r["o_bits"] < 0 for r in regular),
            newly_eligible=len(recovered),
            newly_eligible_negative=sum(r["o_bits"] < 0 for r in recovered),
            matched_sign_changes=sum(r["o_bits"] * p["o_bits"] < 0 for r, p in zip(reduced, outputs)
                                      if r["status"] == p["status"] == "ok")),
        first_window=dict(start=ticks[0], end=ticks[149],
                          old_o_nats=_legacy(x[:150])[0],
                          old_o_nats_complexity_times_1000=_legacy(scaled)[0],
                          term_only_o_nats=fixed_term[0],
                          new_o_bits=corrected[0],
                          new_o_bits_complexity_times_1000=gaussian_information(scaled)["o_bits"]),
    )


def replay(path):
    """Open the original ZIP read-only and reproduce two instrument checks."""
    with zipfile.ZipFile(Path(path)) as z:
        return {"vdm_te": _te(z), "aura_o": _aura(z)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path, help="Original Mirum analysis tools ZIP")
    args = parser.parse_args()
    print(json.dumps(replay(args.archive), indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
