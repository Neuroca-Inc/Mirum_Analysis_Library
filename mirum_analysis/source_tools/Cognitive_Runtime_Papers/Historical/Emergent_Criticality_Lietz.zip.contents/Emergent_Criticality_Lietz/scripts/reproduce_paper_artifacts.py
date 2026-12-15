#!/usr/bin/env python3
"""
Reproduce derived artifacts (tables + figures) for:

  Emergent Criticality and Avalanche Scaling in Non-Trained Cognitive Firing Patterns

Usage (from the bundle root):
  python scripts/reproduce_paper_artifacts.py --upstream-dir upstream_packages --out-dir derived_artifacts

This script is deterministic:
- No network access
- Fixed RNG seed for the shuffle surrogate
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import shutil
import zipfile
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import welch
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


# -----------------------------
# Utility: hashing
# -----------------------------
def sha256_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            b = f.read(chunk_size)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def write_sha256_manifest(root: Path, out_path: Path) -> None:
    """
    Write SHA256 hashes for all files under `root` (relative paths as keys),
    excluding the manifest file itself if it lives under `root`.
    """
    items = {}
    for p in sorted(root.rglob("*")):
        if not p.is_file():
            continue
        rel = str(p.relative_to(root))
        if p.resolve() == out_path.resolve():
            continue
        items[rel] = sha256_file(p)
    out_path.write_text(json.dumps(items, indent=2, sort_keys=True) + "\n", encoding="utf-8")


# -----------------------------
# Avalanche + fitting helpers
# -----------------------------
def detect_avalanches_excess(series: np.ndarray, thr: float) -> tuple[np.ndarray, np.ndarray]:
    """
    Threshold-based avalanches:
      - event = maximal contiguous run where series[t] > thr
      - duration = run length (ticks)
      - size = sum(series[t] - thr) over the run (excess size)

    Returns:
      durations (float), sizes (float)
    """
    s = np.asarray(series, dtype=float)
    above = s > thr
    durations = []
    sizes = []
    i = 0
    n = len(s)
    while i < n:
        if not above[i]:
            i += 1
            continue
        size = 0.0
        start = i
        while i < n and above[i]:
            size += (s[i] - thr)
            i += 1
        end = i - 1
        durations.append(float(end - start + 1))
        sizes.append(float(size))
    return np.array(durations, dtype=float), np.array(sizes, dtype=float)


def ccdf_vals(x: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    x = x[x > 0]
    xs = np.sort(x)
    n = len(xs)
    if n == 0:
        return np.array([]), np.array([])
    uniq, counts = np.unique(xs, return_counts=True)
    tail_counts = np.cumsum(counts[::-1])[::-1]
    ccdf = tail_counts / n
    return uniq, ccdf


@dataclass
class PowerLawFit:
    alpha: float
    xmin: float
    n_tail: int
    ks: float


def fit_powerlaw_continuous(x: np.ndarray, min_tail: int = 50) -> PowerLawFit:
    """
    Continuous power-law tail fit using Clauset-style KS scanning:
      - candidates = unique x values
      - choose xmin with minimal KS among those yielding n_tail >= min_tail
      - alpha = MLE for continuous tail

    This is a pragmatic fit used for sensitivity analysis and surrogate checks.
    The manuscript's headline values are taken from the provided
    `avalanche_scaling.csv` tables (upstream proof artifacts).
    """
    x = np.asarray(x, dtype=float)
    x = x[np.isfinite(x)]
    x = x[x > 0]
    if x.size < min_tail:
        return PowerLawFit(alpha=float("nan"), xmin=float("nan"), n_tail=0, ks=float("nan"))

    candidates = np.unique(x)
    candidates = candidates[np.isfinite(candidates)]
    candidates = np.sort(candidates)

    best: PowerLawFit | None = None
    for xmin in candidates:
        tail = x[x >= xmin]
        n = tail.size
        if n < min_tail:
            continue
        denom = np.sum(np.log(tail / xmin))
        if denom <= 0:
            continue
        alpha = 1.0 + n / denom

        tail_sorted = np.sort(tail)
        ecdf = np.arange(1, n + 1) / n
        model = 1.0 - (xmin / tail_sorted) ** (alpha - 1.0)
        ks = float(np.max(np.abs(ecdf - model)))

        if best is None or ks < best.ks:
            best = PowerLawFit(alpha=float(alpha), xmin=float(xmin), n_tail=int(n), ks=float(ks))

    if best is None:
        return PowerLawFit(alpha=float("nan"), xmin=float("nan"), n_tail=0, ks=float("nan"))
    return best


def fit_duration_powerlaw(dur: np.ndarray, min_tail: int = 50, xmin_min: int = 3) -> PowerLawFit:
    """
    Continuous approximation for duration power-law fits with a minimum xmin.
    This avoids trivial xmin=1 fits dominated by binning.

    Returns a PowerLawFit with alpha, xmin (integer as float), tail count, KS.
    """
    x = np.asarray(dur, dtype=float)
    x = x[np.isfinite(x)]
    x = x[x > 0]
    if x.size < min_tail:
        return PowerLawFit(alpha=float("nan"), xmin=float("nan"), n_tail=0, ks=float("nan"))

    candidates = np.unique(x).astype(int)
    candidates = np.sort(candidates)

    best: PowerLawFit | None = None
    for xmin in candidates:
        if xmin < xmin_min:
            continue
        tail = x[x >= xmin]
        n = tail.size
        if n < min_tail:
            continue
        denom = np.sum(np.log(tail / xmin))
        if denom <= 0:
            continue
        alpha = 1.0 + n / denom

        tail_sorted = np.sort(tail)
        ecdf = np.arange(1, n + 1) / n
        model = 1.0 - (xmin / tail_sorted) ** (alpha - 1.0)
        ks = float(np.max(np.abs(ecdf - model)))

        if best is None or ks < best.ks:
            best = PowerLawFit(alpha=float(alpha), xmin=float(xmin), n_tail=int(n), ks=float(ks))

    if best is None:
        return PowerLawFit(alpha=float("nan"), xmin=float("nan"), n_tail=0, ks=float("nan"))
    return best


def fit_gamma_size_vs_dur(durations: np.ndarray, sizes: np.ndarray, min_count_per_dur: int = 2, min_dur: float | None = None) -> float:
    durations = np.asarray(durations, dtype=float)
    sizes = np.asarray(sizes, dtype=float)
    if min_dur is not None and np.isfinite(min_dur):
        mask = durations >= min_dur
        durations = durations[mask]
        sizes = sizes[mask]

    uniq = np.unique(durations)
    xs = []
    ys = []
    for d in uniq:
        mask = durations == d
        if mask.sum() < min_count_per_dur:
            continue
        m = float(np.mean(sizes[mask]))
        if m <= 0:
            continue
        xs.append(np.log(d))
        ys.append(np.log(m))

    if len(xs) < 2:
        return float("nan")

    slope = np.polyfit(np.array(xs), np.array(ys), 1)[0]
    return float(slope)


# -----------------------------
# PSD helpers
# -----------------------------
def psd_slope_welch(x: np.ndarray, fs: float = 10.0, nperseg: int = 1024, fmin: float = 0.05, fmax: float = 1.5) -> tuple[float, np.ndarray, np.ndarray]:
    """
    Welch PSD and log-log slope beta computed over [fmin,fmax].
    Returns (beta, f, Pxx).
    """
    x = np.asarray(x, dtype=float)
    f, P = welch(x, fs=fs, nperseg=min(nperseg, len(x)))
    mask = (f >= fmin) & (f <= fmax) & (P > 0)
    if mask.sum() < 2:
        return float("nan"), f, P
    slope, intercept = np.polyfit(np.log(f[mask]), np.log(P[mask]), 1)
    beta = float(-slope)
    return beta, f, P


# -----------------------------
# Artifact generation
# -----------------------------
def extract_from_zip(zip_path: Path, member: str) -> bytes:
    with zipfile.ZipFile(zip_path, "r") as z:
        return z.read(member)


def ensure_dir(p: Path) -> None:
    p.mkdir(parents=True, exist_ok=True)


def save_fig(path: Path) -> None:
    plt.tight_layout()
    plt.savefig(path, dpi=200)
    plt.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream-dir", type=Path, required=True, help="Folder containing upstream_packages/*.zip")
    ap.add_argument("--out-dir", type=Path, required=True, help="Output folder for derived_artifacts")
    args = ap.parse_args()

    upstream = args.upstream_dir
    out_dir = args.out_dir
    fig_dir = out_dir / "figures"
    tab_dir = out_dir / "tables"
    ensure_dir(fig_dir)
    ensure_dir(tab_dir)

    # Required upstream packages
    offline_zip = upstream / "vdm_four_proofs_offline_analysis_pack_v1.zip"
    fullrun_zip = upstream / "vdm_four_proofs_fullrun_pack_v2.zip"
    bus_zip = upstream / "vdm_bus_faithful_consciousness_results.zip"

    for p in [offline_zip, fullrun_zip, bus_zip]:
        if not p.exists():
            raise FileNotFoundError(f"Missing upstream package: {p}")

    # ---- Copy upstream tables used directly ----
    (tab_dir / "table_psd_slopes.csv").write_bytes(extract_from_zip(offline_zip, "vdm_four_proofs_pack/tables/psd_slopes.csv"))
    (tab_dir / "table_avalanche_scaling.csv").write_bytes(extract_from_zip(offline_zip, "vdm_four_proofs_pack/tables/avalanche_scaling.csv"))
    (tab_dir / "table_proof2_avalanche_summary.csv").write_bytes(extract_from_zip(fullrun_zip, "vdm_four_proofs_fullrun_pack_v2/tables/proof2_avalanche_summary.csv"))
    (tab_dir / "table_bus_faithful_consciousness_summary.csv").write_bytes(extract_from_zip(bus_zip, "bus_faithful_consciousness_summary.csv"))
    (tab_dir / "table_bus_avalanche_fit_summary.csv").write_bytes(extract_from_zip(bus_zip, "avalanche_fit_summary.csv"))
    (tab_dir / "table_bus_multiscale_permutation_entropy.csv").write_bytes(extract_from_zip(bus_zip, "multiscale_permutation_entropy.csv"))
    (tab_dir / "table_bus_correlation_dimension_curve.csv").write_bytes(extract_from_zip(bus_zip, "correlation_dimension_curve.csv"))
    (tab_dir / "table_bus_dfa_signals.csv").write_bytes(extract_from_zip(bus_zip, "dfa_bus_signals.csv"))

    # ---- Copy upstream figures used directly ----
    (fig_dir / "fig1_psd_firing_var_mid.png").write_bytes(extract_from_zip(offline_zip, "vdm_four_proofs_pack/figures/fig2_psd_firing_var_mid.png"))
    (fig_dir / "fig2_avalanche_size_ccdf_mid.png").write_bytes(extract_from_zip(offline_zip, "vdm_four_proofs_pack/figures/fig2b_avalanche_size_ccdf_mid.png"))

    (fig_dir / "figS1_psd_firing_var_steady.png").write_bytes(extract_from_zip(fullrun_zip, "vdm_four_proofs_fullrun_pack_v2/figures/proof2_psd_firing_var_steady.png"))
    (fig_dir / "figS2_avalanche_size_ccdf_firing_var.png").write_bytes(extract_from_zip(fullrun_zip, "vdm_four_proofs_fullrun_pack_v2/figures/proof2_avalanche_size_ccdf_firing_var.png"))
    (fig_dir / "figS3_avalanche_duration_ccdf_firing_var.png").write_bytes(extract_from_zip(fullrun_zip, "vdm_four_proofs_fullrun_pack_v2/figures/proof2_avalanche_duration_ccdf_firing_var.png"))

    (fig_dir / "figS4_multiscale_permutation_entropy.png").write_bytes(extract_from_zip(bus_zip, "multiscale_permutation_entropy.png"))
    (fig_dir / "figS5_correlation_dimension.png").write_bytes(extract_from_zip(bus_zip, "correlation_dimension.png"))

    # ---- Derived figures from upstream tables ----
    psd = pd.read_csv(tab_dir / "table_psd_slopes.csv")
    aval = pd.read_csv(tab_dir / "table_avalanche_scaling.csv")

    seg_order = {"begin": 0, "mid": 1, "end": 2}
    segments = ["begin", "mid", "end"]
    sel_vars = ["firing_var", "active_edges"]

    # fig3: PSD beta by segment
    psd_sel = psd[psd["var"].isin(sel_vars)].copy()
    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    xloc = np.arange(len(segments))
    width = 0.35
    for i, varname in enumerate(sel_vars):
        vals = []
        for seg in segments:
            vals.append(float(psd_sel[(psd_sel["segment"] == seg) & (psd_sel["var"] == varname)]["beta"].values[0]))
        ax.bar(xloc + (i - 0.5) * width, vals, width, label=varname)
    ax.set_xticks(xloc)
    ax.set_xticklabels(segments)
    ax.set_ylabel("PSD slope β")
    ax.set_title("Spectral scaling exponents by segment (Welch PSD slope)")
    ax.legend()
    save_fig(fig_dir / "fig3_psd_beta_by_segment.png")

    # fig4/5/6: avalanche exponents by segment
    aval_sel = aval[aval["var"].isin(sel_vars)].copy()

    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    for varname in sel_vars:
        vals = [float(aval_sel[(aval_sel["segment"] == seg) & (aval_sel["var"] == varname)]["size_alpha"].values[0]) for seg in segments]
        ax.plot(segments, vals, marker="o", label=varname)
    ax.set_ylabel("Power-law exponent α (size)")
    ax.set_title("Avalanche size scaling exponents by segment (q=0.75 threshold)")
    ax.legend()
    save_fig(fig_dir / "fig4_avalanche_size_alpha_by_segment.png")

    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    for varname in sel_vars:
        vals = [float(aval_sel[(aval_sel["segment"] == seg) & (aval_sel["var"] == varname)]["dur_alpha"].values[0]) for seg in segments]
        ax.plot(segments, vals, marker="o", label=varname)
    ax.set_ylabel("Power-law exponent α (duration)")
    ax.set_title("Avalanche duration scaling exponents by segment (q=0.75 threshold)")
    ax.legend()
    save_fig(fig_dir / "fig5_avalanche_dur_alpha_by_segment.png")

    fig, ax = plt.subplots(figsize=(6.5, 3.8))
    for varname in sel_vars:
        vals = [float(aval_sel[(aval_sel["segment"] == seg) & (aval_sel["var"] == varname)]["gamma_size_vs_dur"].values[0]) for seg in segments]
        ax.plot(segments, vals, marker="o", label=varname)
    ax.set_ylabel("γ in <size|duration> ∝ duration^γ")
    ax.set_title("Size–duration scaling exponent by segment")
    ax.legend()
    save_fig(fig_dir / "fig6_gamma_size_vs_dur_by_segment.png")

    # ---- Derived analyses from tick table: surrogate + threshold sensitivity ----
    tick_bytes = extract_from_zip(fullrun_zip, "vdm_four_proofs_fullrun_pack_v2/tables/tick_table_full.csv.gz")
    tick = pd.read_csv(io.BytesIO(tick_bytes), compression="gzip", usecols=["t", "firing_var"])
    mid = tick[(tick["t"] >= 8264) & (tick["t"] <= 16504)]
    x = mid["firing_var"].values.astype(float)

    # PSD: original vs shuffled
    rng = np.random.default_rng(0)
    x_shuf = rng.permutation(x)

    beta_o, f_o, P_o = psd_slope_welch(x, fs=10.0, fmin=0.05, fmax=1.5)
    beta_s, f_s, P_s = psd_slope_welch(x_shuf, fs=10.0, fmin=0.05, fmax=1.5)

    def fit_line(f, P, fmin=0.05, fmax=1.5):
        mask = (f >= fmin) & (f <= fmax) & (P > 0)
        slope, intercept = np.polyfit(np.log(f[mask]), np.log(P[mask]), 1)
        return slope, intercept

    slope_o, intercept_o = fit_line(f_o, P_o)
    slope_s, intercept_s = fit_line(f_s, P_s)

    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    ax.loglog(f_o[1:], P_o[1:], label=f"original (β={-slope_o:.2f})")
    ax.loglog(f_s[1:], P_s[1:], label=f"shuffled (β={-slope_s:.2f})")
    f_line = np.logspace(np.log10(0.05), np.log10(1.5), 50)
    ax.loglog(f_line, np.exp(intercept_o + slope_o * np.log(f_line)), linestyle="--")
    ax.loglog(f_line, np.exp(intercept_s + slope_s * np.log(f_line)), linestyle="--")
    ax.set_xlabel("Frequency (Hz)")
    ax.set_ylabel("PSD")
    ax.set_title("Mid-window PSD: original vs shuffled surrogate")
    ax.legend()
    save_fig(fig_dir / "fig7_psd_original_vs_shuffled_mid.png")

    # Avalanche CCDF: original vs shuffled
    q = 0.75
    thr_o = float(np.quantile(x, q))
    thr_s = float(np.quantile(x_shuf, q))
    dur_o, size_o = detect_avalanches_excess(x, thr_o)
    dur_s, size_s = detect_avalanches_excess(x_shuf, thr_s)

    u_o, ccdf_o = ccdf_vals(size_o)
    u_s, ccdf_s = ccdf_vals(size_s)

    fig, ax = plt.subplots(figsize=(6.5, 4.2))
    ax.loglog(u_o, ccdf_o, marker=".", linestyle="none", label="original")
    ax.loglog(u_s, ccdf_s, marker=".", linestyle="none", label="shuffled")
    ax.set_xlabel("Avalanche size S (excess sum)")
    ax.set_ylabel("CCDF P(S ≥ s)")
    ax.set_title("Avalanche size CCDF: original vs shuffled (mid window, q=0.75)")
    ax.legend()
    save_fig(fig_dir / "fig8_avalanche_size_ccdf_original_vs_shuffled.png")

    # Threshold sensitivity
    qs = [0.65, 0.70, 0.75, 0.80, 0.85]
    rows = []
    for qq in qs:
        thr = float(np.quantile(x, qq))
        dur, size = detect_avalanches_excess(x, thr)
        fitS = fit_powerlaw_continuous(size, min_tail=50)
        fitT = fit_duration_powerlaw(dur, min_tail=50, xmin_min=3)
        gamma = fit_gamma_size_vs_dur(dur, size, min_count_per_dur=2, min_dur=fitT.xmin if np.isfinite(fitT.xmin) else None)
        rows.append({
            "q": qq,
            "thr": thr,
            "n_aval": int(len(dur)),
            "alpha_S": float(fitS.alpha),
            "S_min": float(fitS.xmin),
            "n_S": int(fitS.n_tail),
            "alpha_T": float(fitT.alpha),
            "T_min": float(fitT.xmin),
            "n_T": int(fitT.n_tail),
            "gamma": float(gamma),
        })
    sens = pd.DataFrame(rows)
    (tab_dir / "table_threshold_sensitivity_mid.csv").write_text(sens.to_csv(index=False), encoding="utf-8")

    fig, ax = plt.subplots(figsize=(6.5, 4.0))
    ax.plot(sens["q"], sens["alpha_S"], marker="o", label=r"$\alpha_S$ (size)")
    ax.plot(sens["q"], sens["alpha_T"], marker="o", label=r"$\alpha_T$ (duration)")
    ax.set_xlabel("Threshold quantile q")
    ax.set_ylabel("Fitted exponent α")
    ax.set_title("Threshold sensitivity (mid window, firing_var)")
    ax.legend()
    save_fig(fig_dir / "fig10_threshold_sensitivity_exponents.png")

    fig, ax = plt.subplots(figsize=(6.5, 4.0))
    ax.plot(sens["q"], sens["gamma"], marker="o", label=r"$\gamma$")
    ax.set_xlabel("Threshold quantile q")
    ax.set_ylabel(r"Size–duration exponent $\gamma$")
    ax.set_title("Threshold sensitivity of size–duration coupling (mid window)")
    ax.legend()
    save_fig(fig_dir / "fig11_threshold_sensitivity_gamma.png")

    # Key mid metrics table + canonical deltas
    # (use the upstream tables for headline numbers; these are convenience summaries)
    mid_psd = psd[psd["segment"] == "mid"].set_index("var")
    mid_aval = aval[aval["segment"] == "mid"].set_index("var")
    rows = []
    for varname in ["firing_var", "active_edges"]:
        if varname not in mid_psd.index or varname not in mid_aval.index:
            continue
        rows.append({
            "var": varname,
            "psd_beta": float(mid_psd.loc[varname, "beta"]),
            "av_n_aval": int(mid_aval.loc[varname, "n_aval"]),
            "av_threshold_q": float(mid_aval.loc[varname, "threshold_q"]),
            "av_threshold": float(mid_aval.loc[varname, "threshold"]),
            "size_alpha": float(mid_aval.loc[varname, "size_alpha"]),
            "size_xmin": float(mid_aval.loc[varname, "size_xmin"]),
            "size_n_tail": int(mid_aval.loc[varname, "size_n_tail"]),
            "dur_alpha": float(mid_aval.loc[varname, "dur_alpha"]),
            "dur_xmin": float(mid_aval.loc[varname, "dur_xmin"]),
            "dur_n_tail": int(mid_aval.loc[varname, "dur_n_tail"]),
            "gamma_size_vs_dur": float(mid_aval.loc[varname, "gamma_size_vs_dur"]),
        })
    key = pd.DataFrame(rows)
    key.to_csv(tab_dir / "table1_key_metrics_mid_segment.csv", index=False)

    canonical = {"psd_beta": 1.0, "size_alpha": 1.5, "dur_alpha": 2.0, "gamma_size_vs_dur": 2.0}
    cmp = key[["var", "psd_beta", "size_alpha", "dur_alpha", "gamma_size_vs_dur"]].copy()
    for col, can in canonical.items():
        cmp[f"{col}_canonical"] = can
        cmp[f"{col}_delta"] = cmp[col] - can
    cmp.to_csv(tab_dir / "table2_canonical_comparison.csv", index=False)

    # Surrogate summary table (from the derived computations above)
    # Use the pragmatic fits to show qualitative failure under shuffling.
    fitS_o = fit_powerlaw_continuous(size_o, min_tail=50)
    fitT_o = fit_duration_powerlaw(dur_o, min_tail=50, xmin_min=3)
    fitS_s = fit_powerlaw_continuous(size_s, min_tail=50)
    fitT_s = fit_duration_powerlaw(dur_s, min_tail=50, xmin_min=3)
    sur = pd.DataFrame([
        {"condition": "original", "psd_beta": beta_o, "n_aval": int(len(dur_o)), "max_dur": float(np.max(dur_o)),
         "alpha_S": fitS_o.alpha, "S_min": fitS_o.xmin, "n_S": fitS_o.n_tail, "ks_S": fitS_o.ks,
         "alpha_T": fitT_o.alpha, "T_min": fitT_o.xmin, "n_T": fitT_o.n_tail, "ks_T": fitT_o.ks},
        {"condition": "shuffled", "psd_beta": beta_s, "n_aval": int(len(dur_s)), "max_dur": float(np.max(dur_s)),
         "alpha_S": fitS_s.alpha, "S_min": fitS_s.xmin, "n_S": fitS_s.n_tail, "ks_S": fitS_s.ks,
         "alpha_T": fitT_s.alpha, "T_min": fitT_s.xmin, "n_T": fitT_s.n_tail, "ks_T": fitT_s.ks},
    ])
    sur.to_csv(tab_dir / "table3_surrogate_mid_comparison.csv", index=False)

    # Write manifest for out_dir
    write_sha256_manifest(out_dir, out_dir / "SHA256_MANIFEST.json")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
