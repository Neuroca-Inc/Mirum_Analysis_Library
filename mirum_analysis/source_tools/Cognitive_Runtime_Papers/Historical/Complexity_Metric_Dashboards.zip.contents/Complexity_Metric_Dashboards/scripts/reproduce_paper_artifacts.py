#!/usr/bin/env python3

"""
Reproduce derived artifacts for:
  "Complexity Metric Dashboards for Artificial Consciousness"

This script is designed to run from the root of the bundle directory.

It:
- extracts upstream packages
- computes derived figures + tables used in the manuscript
- writes a SHA256 manifest for reproducibility

Dependencies:
  python>=3.10, numpy, pandas, matplotlib, statsmodels
"""

from __future__ import annotations

import argparse
import hashlib
import math
import os
import shutil
import sys
import tempfile
import zipfile
import warnings
from dataclasses import dataclass
from typing import Dict, Iterable, List, Tuple

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from statsmodels.tsa.stattools import grangercausalitytests


# ----------------------------
# Small utilities
# ----------------------------

def sha256_file(path: str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def ensure_dir(path: str) -> None:
    os.makedirs(path, exist_ok=True)


def unzip_to_temp(zip_path: str, out_dir: str) -> None:
    with zipfile.ZipFile(zip_path, "r") as z:
        z.extractall(out_dir)


# ----------------------------
# Complexity helpers (LZ)
# ----------------------------

def lz_complexity_binary(bits: Iterable[int]) -> int:
    """
    LZ76 complexity count (Kaspar & Schuster style implementation).
    bits must be 0/1.
    """
    s = "".join("1" if int(b) else "0" for b in bits)
    n = len(s)
    if n == 0:
        return 0
    i = 0
    c = 1
    l = 1
    k = 1
    k_max = 1
    while True:
        if l + k > n:
            c += 1
            break
        if s[i + k - 1] == s[l + k - 1]:
            k += 1
            if l + k > n:
                c += 1
                break
        else:
            if k > k_max:
                k_max = k
            i += 1
            if i == l:
                c += 1
                l += k_max
                if l >= n:
                    break
                i = 0
                k = 1
                k_max = 1
            else:
                k = 1
    return c


def lz_norm(bits: Iterable[int]) -> float:
    bits_list = list(int(b) for b in bits)
    n = len(bits_list)
    if n <= 1:
        return 0.0
    c = lz_complexity_binary(bits_list)
    return (c * math.log2(n)) / n


# ----------------------------
# Granger density
# ----------------------------

def granger_density(
    df: pd.DataFrame,
    vars_: List[str],
    maxlag: int = 5,
    alpha: float = 0.01,
) -> Tuple[float, pd.DataFrame, pd.DataFrame]:
    """
    Pairwise lag-maxlag Granger SSR F-tests among vars_.

    Returns:
      density in [0,1],
      p-value matrix (cause x effect),
      F-stat matrix (cause x effect)
    """
    data = df[vars_].dropna().copy()
    # standardize
    data = (data - data.mean()) / data.std(ddof=0)

    pvals = pd.DataFrame(np.nan, index=vars_, columns=vars_)
    fstats = pd.DataFrame(np.nan, index=vars_, columns=vars_)

    for x in vars_:
        for y in vars_:
            if x == y:
                continue
            arr = data[[y, x]].values
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                res = grangercausalitytests(arr, maxlag=maxlag, verbose=False)
            f, p, _, _ = res[maxlag][0]["ssr_ftest"]
            pvals.loc[x, y] = float(p)
            fstats.loc[x, y] = float(f)

    sig = (pvals < alpha) & (~pvals.isna())
    denom = len(vars_) * (len(vars_) - 1)
    density = float(sig.sum().sum() / denom)
    return density, pvals, fstats


# ----------------------------
# Event selection & EPCI
# ----------------------------

def select_nonoverlapping(sorted_ticks: List[int], min_sep: int) -> List[int]:
    out: List[int] = []
    last = -10**18
    for t in sorted_ticks:
        if t - last >= min_sep:
            out.append(t)
            last = t
    return out


def epci(
    zdata: pd.DataFrame,
    event_ticks: List[int],
    win_len: int = 256,
    z_thr: float = 2.0,
) -> Tuple[np.ndarray, List[int]]:
    vals: List[float] = []
    valid: List[int] = []
    max_tick = int(zdata.index.max())
    for t0 in event_ticks:
        t1 = t0 + win_len - 1
        if t1 > max_tick:
            continue
        window = zdata.loc[t0:t1]
        bits = (window.values > z_thr).astype(int).flatten(order="C")
        vals.append(lz_norm(bits))
        valid.append(t0)
    return np.array(vals, dtype=float), valid


# ----------------------------
# Main
# ----------------------------

def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream-dir", default="upstream_packages", help="Directory containing upstream .zip packages")
    ap.add_argument("--out-dir", default="derived_artifacts", help="Directory for derived outputs (tables, figures)")
    args = ap.parse_args()

    upstream_dir = args.upstream_dir
    out_dir = args.out_dir
    fig_dir = os.path.join(out_dir, "figures")
    tab_dir = os.path.join(out_dir, "tables")
    ensure_dir(fig_dir)
    ensure_dir(tab_dir)

    # Upstream packages (expected names)
    pkg_conscious = os.path.join(upstream_dir, "consciousness_package.zip")
    pkg_bus = os.path.join(upstream_dir, "vdm_bus_faithful_consciousness_results.zip")
    pkg_new = os.path.join(upstream_dir, "vdm_new_consciousness_results_2.zip")

    for p in [pkg_conscious, pkg_bus, pkg_new]:
        if not os.path.exists(p):
            raise FileNotFoundError(f"Missing upstream package: {p}")

    with tempfile.TemporaryDirectory() as td:
        # Extract all upstream packages into temp dirs
        cdir = os.path.join(td, "consciousness")
        bdir = os.path.join(td, "bus")
        ndir = os.path.join(td, "new")
        ensure_dir(cdir); ensure_dir(bdir); ensure_dir(ndir)
        unzip_to_temp(pkg_conscious, cdir)
        unzip_to_temp(pkg_bus, bdir)
        unzip_to_temp(pkg_new, ndir)

        # Load core tables
        ts_path = os.path.join(cdir, "data", "timeseries_core.csv")
        seg_path = os.path.join(cdir, "data", "regime_segments.csv")
        psd_path = os.path.join(cdir, "data", "psd_slopes_welch.csv")

        plane_path = os.path.join(ndir, "complexity_entropy_plane_firing_var.csv")
        dfa_path = os.path.join(ndir, "dfa_alpha_summary.csv")

        bus_summary_path = os.path.join(bdir, "bus_faithful_consciousness_summary.csv")
        mpe_path = os.path.join(bdir, "multiscale_permutation_entropy.csv")

        ts = pd.read_csv(ts_path)
        seg = pd.read_csv(seg_path)
        psd = pd.read_csv(psd_path)
        plane = pd.read_csv(plane_path)
        dfa = pd.read_csv(dfa_path)
        bus_summary = pd.read_csv(bus_summary_path)
        mpe = pd.read_csv(mpe_path)

        # Basic integrity gate
        required_cols = [
            "tick_idx", "phase", "connectome_entropy", "complexity_cycles",
            "firing_var", "vt_unique", "text_emissions", "active_synapses",
            "sie_v2_reward_mean", "sie_novelty",
        ]
        missing = [c for c in required_cols if c not in ts.columns]
        if missing:
            raise ValueError(f"timeseries_core.csv missing columns: {missing}")
        if len(ts) == 0:
            raise ValueError("timeseries_core.csv is empty")

        # Work on unique tick_idx index
        ts = ts.sort_values("tick_idx").set_index("tick_idx")
        tick_count = len(ts)

        # Windowed metrics (plane provides window bounds + permutation entropy)
        # Map plane's absolute t_start/t_end to tick_idx by aligning to first tick
        # (plane is expected to be consistent with timeseries tick indexing in the supplied packages)
        base_t = int(ts["t"].min()) if "t" in ts.columns else None
        if base_t is None:
            raise ValueError("timeseries_core.csv lacks 't' column needed to align with plane windows")

        # map t -> tick_idx using the first occurrence
        t_to_tick = (ts.reset_index()
                       .groupby("t")["tick_idx"]
                       .min()
                       .to_dict())

        win_rows = []
        window_cols = ["connectome_entropy","complexity_cycles","firing_var","vt_unique","sie_v2_reward_mean","sie_novelty","phase"]
        for _, r in plane.iterrows():
            t0 = int(r["t_start"]); t1 = int(r["t_end"])
            if t0 not in t_to_tick or t1 not in t_to_tick:
                continue
            i0 = int(t_to_tick[t0]); i1 = int(t_to_tick[t1])
            w = ts.loc[i0:i1, window_cols]
            if len(w) == 0:
                continue
            out = {"t_start":t0,"t_end":t1,"i0":i0,"i1":i1,"n":len(w)}
            for c in window_cols[:-1]:
                out[c] = float(w[c].mean())
            # dominant regime
            out["regime_mode"] = int(w["phase"].mode().iloc[0])
            out["perm_entropy_norm"] = float(r["perm_entropy_norm"])
            # LZ on thresholded firing_var within window (z>0)
            fv = w["firing_var"].values
            fv_z = (fv - fv.mean()) / (fv.std(ddof=0) if fv.std(ddof=0) > 0 else 1.0)
            bits = (fv_z > 0).astype(int)
            out["lz_fv_z0_norm"] = float(lz_norm(bits))
            win_rows.append(out)

        win = pd.DataFrame(win_rows)
        if len(win) == 0:
            raise ValueError("No windows matched between plane and timeseries tables")

        # Dashboard heatmap across windows
        metrics_win = win[["perm_entropy_norm","lz_fv_z0_norm","connectome_entropy","complexity_cycles","vt_unique","firing_var"]]
        zwin = (metrics_win - metrics_win.mean()) / metrics_win.std(ddof=0)

        plt.figure(figsize=(10, 3.5))
        plt.imshow(zwin.T.values, aspect="auto", interpolation="nearest")
        plt.yticks(range(zwin.shape[1]), ["PermEnt","LZ(fv)","Entropy","Complexity","VT unique","FiringVar"])
        plt.xlabel("Sliding window index (≈512 ticks/window)")
        plt.title("Multi-metric dashboard (z-scored across windows)")
        # regime boundary heuristic: first change in regime_mode
        rm = win["regime_mode"].values
        ch = np.where(rm[:-1] != rm[1:])[0]
        if len(ch) > 0:
            plt.axvline(ch[0] + 0.5, linestyle="--", linewidth=1)
        plt.colorbar(label="z-score")
        plt.tight_layout()
        fig1 = os.path.join(fig_dir, "fig1_dashboard_heatmap_windows.png")
        plt.savefig(fig1, bbox_inches="tight")
        plt.close()

        # Regime summary
        agg = win.groupby("regime_mode")[["perm_entropy_norm","lz_fv_z0_norm","connectome_entropy","vt_unique"]].mean()
        # Granger densities per regime (4-signal set)
        vars_gc = ["connectome_entropy","complexity_cycles","firing_var","vt_unique"]
        reg_rows = []
        granger_links_rows = []

        for reg in sorted(ts["phase"].unique()):
            sdf = ts[ts["phase"] == reg].reset_index(drop=True)
            dens, pvals, fstats = granger_density(sdf, vars_gc, maxlag=5, alpha=0.01)

            # store links
            for x in vars_gc:
                for y in vars_gc:
                    if x == y:
                        continue
                    granger_links_rows.append({
                        "regime": int(reg),
                        "cause": x,
                        "effect": y,
                        "p_value": float(pvals.loc[x, y]),
                        "f_stat": float(fstats.loc[x, y]),
                        "significant_p<0.01": bool(float(pvals.loc[x, y]) < 0.01),
                    })

            # store regime summary row
            wreg = win[win["regime_mode"] == reg]
            reg_rows.append({
                "regime": int(reg),
                "perm_entropy_mean": float(wreg["perm_entropy_norm"].mean()),
                "lz_fv_mean": float(wreg["lz_fv_z0_norm"].mean()),
                "connectome_entropy_mean": float(wreg["connectome_entropy"].mean()),
                "complexity_cycles_mean": float(wreg["complexity_cycles"].mean()),
                "vt_unique_mean": float(wreg["vt_unique"].mean()),
                "granger_density": float(dens),
                "n_ticks": int((ts["phase"] == reg).sum()),
                "n_windows": int(len(wreg)),
            })

            # plot p-value heatmap (-log10 p), clipped
            m = (-np.log10(pvals)).replace([np.inf], np.nan).clip(upper=10)
            plt.figure(figsize=(4, 3.5))
            plt.imshow(m.values, aspect="auto")
            plt.xticks(range(len(vars_gc)), vars_gc, rotation=45, ha="right", fontsize=7)
            plt.yticks(range(len(vars_gc)), vars_gc, fontsize=7)
            plt.title(f"-log10 p (Granger, lag=5), Regime {reg}")
            plt.colorbar()
            plt.tight_layout()
            outp = os.path.join(fig_dir, f"fig3_granger_pvals_regime{int(reg)}.png")
            plt.savefig(outp, bbox_inches="tight")
            plt.close()

        reg_df = pd.DataFrame(reg_rows).set_index("regime").sort_index()
        reg_df.to_csv(os.path.join(tab_dir, "table1_regime_metrics.csv"))
        pd.DataFrame(granger_links_rows).to_csv(os.path.join(tab_dir, "table2_granger_links.csv"), index=False)

        # Regime heatmap: z-score across regimes (small-N so interpret as sign chart)
        dash = reg_df[["perm_entropy_mean","lz_fv_mean","granger_density","connectome_entropy_mean","vt_unique_mean"]]
        zsum = (dash - dash.mean()) / dash.std(ddof=0)

        plt.figure(figsize=(5, 2.8))
        plt.imshow(zsum.T.values, aspect="auto", interpolation="nearest")
        plt.xticks(range(len(zsum.index)), [f"Regime {r}" for r in zsum.index])
        plt.yticks(range(zsum.shape[1]), ["PermEnt","LZ(fv)","Granger dens","Entropy","VT unique"])
        plt.title("Regime-level dashboard summary (z-score across regimes)")
        plt.colorbar(label="z-score")
        plt.tight_layout()
        fig2 = os.path.join(fig_dir, "fig2_dashboard_heatmap_regimes.png")
        plt.savefig(fig2, bbox_inches="tight")
        plt.close()

        # EPCI: event ticks based on high text emission bursts
        channels = ["connectome_entropy","complexity_cycles","firing_var","active_synapses","vt_unique","sie_v2_reward_mean","sie_novelty"]
        zdata = (ts[channels] - ts[channels].mean()) / ts[channels].std(ddof=0)

        cand = ts[ts["text_emissions"] >= 20].index.values.astype(int).tolist()
        event_ticks = select_nonoverlapping(sorted(cand), min_sep=128)
        epci_vals, epci_ticks = epci(zdata, event_ticks, win_len=256, z_thr=2.0)

        # baseline: no-text ticks, away from events
        base_cand = ts[ts["text_emissions"] == 0].index.values.astype(int)
        base_cand = base_cand[(base_cand >= 256) & (base_cand <= int(ts.index.max()) - 256)]
        event_set = set(epci_ticks)
        filtered = []
        for t in base_cand:
            if all(abs(t - e) >= 256 for e in event_set):
                filtered.append(int(t))
        filtered = np.array(filtered, dtype=int)
        if len(filtered) < 200:
            raise ValueError("Not enough baseline ticks after filtering")
        rng = np.random.default_rng(0)
        baseline_ticks = rng.choice(filtered, size=200, replace=False)
        base_vals, _ = epci(zdata, baseline_ticks.tolist(), win_len=256, z_thr=2.0)

        # plot distribution
        plt.figure(figsize=(6, 3.5))
        plt.hist(base_vals, bins=20, alpha=0.6, label="Baseline (random no-text ticks)", density=True)
        plt.hist(epci_vals, bins=12, alpha=0.6, label="Event-triggered (high text-emission bursts)", density=True)
        plt.xlabel("EPCI = normalized LZ complexity of thresholded multichannel response")
        plt.ylabel("Density")
        plt.title("Event-triggered perturbational complexity proxy (win=256 ticks, z_thr=2.0)")
        plt.legend(fontsize=7)
        plt.tight_layout()
        fig4 = os.path.join(fig_dir, "fig4_epci_distribution.png")
        plt.savefig(fig4, bbox_inches="tight")
        plt.close()

        # EPCI summary table
        epci_summary = pd.DataFrame([{
            "n_events": int(len(epci_vals)),
            "event_mean": float(np.mean(epci_vals)),
            "event_median": float(np.median(epci_vals)),
            "baseline_mean_random200": float(np.mean(base_vals)),
            "baseline_median_random200": float(np.median(base_vals)),
            "z_thr": 2.0,
            "win_len": 256,
        }])
        epci_summary.to_csv(os.path.join(tab_dir, "table3_epci_summary.csv"), index=False)

        # Copy selected upstream figures used in the paper (so the paper can be rebuilt without replotting everything)
        paper_fig_dir = os.path.join("paper_figures")
        ensure_dir(paper_fig_dir)

        # From consciousness package
        for name in ["regime_timeline.png", "complexity_entropy_plane.png", "psd_entropy.png",
                     "entropy_timeseries.png","complexity_timeseries.png","firing_var_timeseries.png"]:
            src = os.path.join(cdir, "figures", name)
            if os.path.exists(src):
                shutil.copy(src, os.path.join(paper_fig_dir, f"src_{name}"))

        # From bus package
        for name in ["multiscale_permutation_entropy.png", "correlation_dimension.png"]:
            src = os.path.join(bdir, name)
            if os.path.exists(src):
                shutil.copy(src, os.path.join(paper_fig_dir, f"src_{name}"))

        # Store upstream summary tables for reference
        bus_summary.to_csv(os.path.join(tab_dir, "table4_bus_faithful_summary.csv"), index=False)
        dfa.to_csv(os.path.join(tab_dir, "table5_dfa_alpha_summary.csv"), index=False)
        psd.to_csv(os.path.join(tab_dir, "table6_psd_slopes.csv"), index=False)
        mpe.to_csv(os.path.join(tab_dir, "table7_multiscale_perm_entropy.csv"), index=False)

    # SHA256 manifest for derived artifacts
    manifest: Dict[str, str] = {}
    for root, _, files in os.walk(out_dir):
        for fn in files:
            path = os.path.join(root, fn)
            rel = os.path.relpath(path, out_dir)
            manifest[rel] = sha256_file(path)

    man_path = os.path.join(out_dir, "SHA256_MANIFEST.json")
    with open(man_path, "w", encoding="utf-8") as f:
        import json
        json.dump(manifest, f, indent=2, sort_keys=True)

    print(f"Wrote {len(manifest)} artifact hashes to {man_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
