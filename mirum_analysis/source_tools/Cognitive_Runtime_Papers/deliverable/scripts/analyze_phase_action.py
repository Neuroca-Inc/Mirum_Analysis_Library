#!/usr/bin/env python3
"""Read-only legacy Mirum phase/action measurement with contiguous endogenous ticks.

The measured outcome is a historical macro:say event, not a demonstrated
sensorimotor success or an independent consciousness measure.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def valid_offsets(endo_ticks: np.ndarray, event_indices: np.ndarray, offset: int):
    indices = event_indices + offset
    within = (indices >= 0) & (indices < len(endo_ticks))
    base = event_indices[within]
    target = indices[within]
    is_adjacent = (endo_ticks[target] - endo_ticks[base]) == offset
    return base[is_adjacent], target[is_adjacent]


def far_from_event(endo_ticks: np.ndarray, event_ticks: np.ndarray, exclusion: int):
    loc = np.searchsorted(event_ticks, endo_ticks)
    rdist = np.where(loc < len(event_ticks), np.abs(event_ticks[np.minimum(loc, len(event_ticks) - 1)] - endo_ticks), np.inf)
    ldist = np.where(loc > 0, np.abs(event_ticks[np.maximum(loc - 1, 0)] - endo_ticks), np.inf)
    return np.minimum(ldist, rdist) > exclusion


def matched_test(frame: pd.DataFrame, signal: str, offset: int, draws: int, exclusion: int, rng: np.random.Generator):
    ticks = frame["endo_tick"].to_numpy(int)
    all_events = np.flatnonzero(frame["did_say"].to_numpy(int) == 1)
    event_base, event_targets = valid_offsets(ticks, all_events, offset)
    candidate_base = np.flatnonzero((frame["did_say"].to_numpy(int) == 0) & far_from_event(ticks, ticks[all_events], exclusion))
    control_base, control_targets = valid_offsets(ticks, candidate_base, offset)
    regime = frame["regime"].to_numpy(int)
    input_present = (frame["input_msgs"].to_numpy(float) > 0).astype(int)
    values = frame[signal].to_numpy(float)
    groups: dict[tuple[int, int], np.ndarray] = {}
    for row in control_base:
        k = (int(regime[row]), int(input_present[row]))
        groups.setdefault(k, []).append(int(row))
    lookups = {k: np.asarray(v, dtype=int) for k, v in groups.items()}
    by_tick = {int(b): int(target) for b, target in zip(control_base, control_targets)}
    groups_by_offset = {k: np.asarray([by_tick[b] for b in v], dtype=int) for k, v in lookups.items()}
    retained = []
    for base, target in zip(event_base, event_targets):
        k = (int(regime[base]), int(input_present[base]))
        if k in groups_by_offset and groups_by_offset[k].size:
            retained.append((int(base), int(target), k))
    if not retained:
        return {"signal": signal, "offset": offset, "error": "no strata-matched comparison"}
    event_vals = values[[target for _, target, _ in retained]]
    control_means = np.zeros(draws, dtype=float)
    for k, count in pd.Series([e[2] for e in retained]).value_counts().items():
        pool = groups_by_offset[k]
        sample = rng.choice(pool, size=(draws, int(count)), replace=True)
        control_means += values[sample].sum(axis=1) / len(retained)
    event_mean = float(np.mean(event_vals))
    null_center = float(np.mean(control_means))
    observed_delta = event_mean - null_center
    centered = control_means - null_center
    p_two_sided = float((1 + np.count_nonzero(np.abs(centered) >= abs(observed_delta))) / (draws + 1))
    return {
        "signal": signal,
        "offset": offset,
        "n_events": len(retained),
        "event_mean": event_mean,
        "matched_control_mean": null_center,
        "difference": observed_delta,
        "matched_null_mean_95pct_range": np.quantile(control_means, [0.025, 0.975]).tolist(),
        "permutation_p_two_sided": p_two_sided,
        "null_draws": draws,
    }


def predictive_model(frame: pd.DataFrame, horizon: int, fraction_train: float):
    ticks = frame["endo_tick"].to_numpy(int)
    i = np.arange(len(frame) - horizon)
    valid = (ticks[i + horizon] - ticks[i]) == horizon
    i = i[valid]
    outcome = frame["did_say"].to_numpy(int)[i + horizon]
    columns = [c for c in frame if re.fullmatch(r"PC\d+", c)]
    columns.sort(key=lambda c: int(c[2:]))
    models = {"all_PCs": columns}
    if "PC3" in columns:
        models["PC3_only"] = ["PC3"]
        models["PCs_without_PC3"] = [c for c in columns if c != "PC3"]
    split = int(len(i) * fraction_train)
    results = []
    for name, subset in models.items():
        x = frame[subset].to_numpy(float)[i]
        y_tr, y_te = outcome[:split], outcome[split:]
        if len(np.unique(y_tr)) < 2 or len(np.unique(y_te)) < 2:
            results.append({"model": name, "horizon_endo_ticks": horizon, "error": "insufficient positive classes"})
            continue
        fitted = make_pipeline(StandardScaler(), LogisticRegression(max_iter=3000, class_weight="balanced", random_state=0))
        fitted.fit(x[:split], y_tr)
        pred = fitted.predict_proba(x[split:])[:, 1]
        results.append({
            "model": name,
            "horizon_endo_ticks": horizon,
            "train_n": int(split),
            "train_positives": int(y_tr.sum()),
            "test_n": int(len(y_te)),
            "test_positives": int(y_te.sum()),
            "test_prevalence": float(y_te.mean()),
            "roc_auc": float(roc_auc_score(y_te, pred)),
            "average_precision": float(average_precision_score(y_te, pred)),
        })
    return results


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--tick-csv", type=Path, required=True)
    arg.add_argument("--outdir", type=Path, required=True)
    arg.add_argument("--seed", type=int, default=20261008)
    arg.add_argument("--null-draws", type=int, default=2000)
    arg.add_argument("--exclude-near-action", type=int, default=10)
    arg.add_argument("--train-fraction", type=float, default=0.7)
    args = arg.parse_args()
    if not 0 < args.train_fraction < 1:
        raise ValueError("train-fraction must be inside (0,1)")
    if args.null_draws < 100:
        raise ValueError("Use at least 100 randomization draws")
    args.outdir.mkdir(parents=True, exist_ok=True)
    src = pd.read_csv(args.tick_csv)
    src = src.rename(columns={"t": "endo_tick"})
    required = {"endo_tick", "did_say", "regime", "input_msgs", "PC3"}
    if missing := required.difference(src):
        raise ValueError(f"Required columns missing: {sorted(missing)}")
    if src.endo_tick.isna().any() or src.endo_tick.duplicated().any() or not src.endo_tick.is_monotonic_increasing:
        raise ValueError("endo_tick must be complete, unique, and ascending")
    if src[list(required)].isna().any().any():
        raise ValueError("Required columns contain nulls")
    ticks = src.endo_tick.to_numpy(int)
    gaps = np.diff(ticks)
    signal_cols = [c for c in src if re.fullmatch(r"PC\d+", c)]
    signal_cols.sort(key=lambda c: int(c[2:]))
    summary = {
        "source_sha256": sha256_file(args.tick_csv),
        "dataset_label": "archived_1k_internal_PCA_motor_events",
        "rows": len(src),
        "first_endo_tick": int(ticks[0]),
        "last_endo_tick": int(ticks[-1]),
        "n_did_say": int(src.did_say.sum()),
        "observed_action_rate": float(src.did_say.mean()),
        "n_gaps": int(np.sum(gaps != 1)),
        "unobserved_endo_ticks_within_extent": int(ticks[-1] - ticks[0] + 1 - len(src)),
        "max_consecutive_unobserved_ticks": int(max(0, np.max(gaps) - 1)),
        "regime_counts": {str(k): int(v) for k, v in src.regime.value_counts().sort_index().items()},
        "raw_regime_label_changes": int(np.count_nonzero(np.diff(src.regime.to_numpy()) != 0)),
        "source_PC_features": signal_cols,
        "null_method": "regime+contemporaneous-input matched controls, excluding neighboring actions",
        "exclusion_radius_endo_ticks": args.exclude_near_action,
        "random_seed": args.seed,
    }
    rng = np.random.default_rng(args.seed)
    tests = []
    for sig in ["PC3", "PC1"]:
        for offset in ([-1, 0, 1] if sig == "PC3" else [-1]):
            tests.append(matched_test(src, sig, offset, args.null_draws, args.exclude_near_action, rng))
    profile = []
    ix = np.flatnonzero(src.did_say.to_numpy(int) == 1)
    for offset in range(-5, 6):
        _, targets = valid_offsets(ticks, ix, offset)
        for sig in ["PC3", "PC1"]:
            profile.append({"relative_endo_ticks": offset, "signal": sig, "n": len(targets),
                            "mean": float(src[sig].to_numpy(float)[targets].mean()) if len(targets) else float("nan")})
    models = []
    for horizon in (1, 5):
        models.extend(predictive_model(src, horizon, args.train_fraction))
    (args.outdir / "data_audit.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    pd.DataFrame(tests).to_csv(args.outdir / "phase_action_matched_tests.csv", index=False)
    pd.DataFrame(profile).to_csv(args.outdir / "phase_action_event_profile.csv", index=False)
    pd.DataFrame(models).to_csv(args.outdir / "phase_action_heldout_prediction.csv", index=False)
    print(json.dumps({"data_audit": summary, "matched_tests": tests, "predictive_models": models}, indent=2))


if __name__ == "__main__":
    main()
