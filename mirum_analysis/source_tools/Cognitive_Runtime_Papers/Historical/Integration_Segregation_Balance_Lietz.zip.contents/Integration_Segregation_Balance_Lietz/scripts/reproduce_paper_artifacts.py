#!/usr/bin/env python3
"""
Reproduce derived artifacts (tables + figures) for:

  Integration–Segregation Balance in Zero-Training Cognitive Regimes:
  Total Correlation, O-information, and MIP Structure

Usage (from the bundle root):
  python scripts/reproduce_paper_artifacts.py --upstream-dir upstream_packages --out-dir derived_artifacts

This script is deterministic:
- No network access
- No RNG required (purely deterministic transforms)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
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
    Write SHA256 hashes for all files under root (recursive),
    excluding the manifest file itself if it lives under root.
    """
    items = []
    for p in sorted(root.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(root).as_posix()
        if p.resolve() == out_path.resolve():
            continue
        items.append({"path": rel, "sha256": sha256_file(p)})

    out = {
        "root": root.as_posix(),
        "count_files": len(items),
        "files": items,
    }
    out_path.write_text(json.dumps(out, indent=2))


# -----------------------------
# Plot helpers
# -----------------------------
def _epoch_ranges(df: pd.DataFrame, epoch_col: str = "epoch", x_col: str = "tick_center"):
    ranges = []
    for epoch, sub in df.groupby(epoch_col, sort=False):
        ranges.append((epoch, float(sub[x_col].min()), float(sub[x_col].max())))
    return ranges


def plot_timeseries_with_epochs(df: pd.DataFrame, y_col: str, ylabel: str, title: str, outpath: Path) -> None:
    ranges = _epoch_ranges(df)
    x = df["tick_center"].to_numpy()
    y = df[y_col].to_numpy()

    fig, ax = plt.subplots(figsize=(10.5, 3.5))

    epoch_colors = {
        "E0_initial_high_entropy": (0.90, 0.90, 0.90, 0.30),
        "E1_low_entropy_baseline_1": (0.80, 0.90, 1.00, 0.25),
        "E2_high_entropy_plateau": (1.00, 0.85, 0.85, 0.25),
        "E3_low_entropy_baseline_2": (0.80, 0.90, 1.00, 0.25),
    }
    for epoch, xmin, xmax in ranges:
        if xmin == xmax:
            continue
        col = epoch_colors.get(epoch, (0.90, 0.90, 0.90, 0.20))
        ax.axvspan(xmin, xmax, color=col)
        ax.text((xmin + xmax) / 2.0, 0.98, epoch.replace("_", " "),
                ha="center", va="top", transform=ax.get_xaxis_transform(),
                fontsize=8, alpha=0.8)

    ax.plot(x, y, linewidth=1.8)
    ax.set_xlabel("tick_center")
    ax.set_ylabel(ylabel)
    ax.set_title(title)
    ax.grid(True, alpha=0.25)
    fig.tight_layout()
    fig.savefig(outpath, dpi=200)
    plt.close(fig)


def plot_boxplots_tc_o(df_tc: pd.DataFrame, outpath: Path) -> None:
    epochs_order = ["E1_low_entropy_baseline_1", "E2_high_entropy_plateau", "E3_low_entropy_baseline_2"]
    data_tc = [df_tc[df_tc["epoch"] == e]["TC"].to_numpy() for e in epochs_order]
    data_o = [df_tc[df_tc["epoch"] == e]["O"].to_numpy() for e in epochs_order]

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6))
    axes[0].boxplot(data_tc, labels=[e.replace("_", " ") for e in epochs_order], showfliers=False)
    axes[0].set_title("TC by epoch (windowed)")
    axes[0].set_ylabel("TC (nats)")
    axes[0].grid(True, axis="y", alpha=0.25)

    axes[1].boxplot(data_o, labels=[e.replace("_", " ") for e in epochs_order], showfliers=False)
    axes[1].set_title("O-information by epoch (windowed)")
    axes[1].set_ylabel("O (nats)")
    axes[1].grid(True, axis="y", alpha=0.25)

    for ax in axes:
        ax.tick_params(axis="x", labelrotation=20)

    fig.tight_layout()
    fig.savefig(outpath, dpi=200)
    plt.close(fig)


def plot_entropy_scatter(df_tc: pd.DataFrame, outpath: Path) -> None:
    # exclude E0 (single window)
    df = df_tc[df_tc["epoch"] != "E0_initial_high_entropy"].copy()
    x = df["entropy_window_mean"].to_numpy()

    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6))
    for ax, metric, ylabel in [(axes[0], "TC", "TC (nats)"), (axes[1], "O", "O (nats)")]:
        y = df[metric].to_numpy()
        ax.scatter(x, y, s=18, alpha=0.7)
        m, b = np.polyfit(x, y, 1)
        xx = np.linspace(x.min(), x.max(), 200)
        ax.plot(xx, m * xx + b, linewidth=2)
        r = float(np.corrcoef(x, y)[0, 1])
        ax.set_title(f"{metric} vs entropy (r={r:.2f})")
        ax.set_xlabel("window-mean connectome entropy")
        ax.set_ylabel(ylabel)
        ax.grid(True, alpha=0.25)

    fig.tight_layout()
    fig.savefig(outpath, dpi=200)
    plt.close(fig)


def plot_mip_summary(df_tc: pd.DataFrame, df_mip: pd.DataFrame, df_single: pd.DataFrame, outpath: Path) -> None:
    ranges = _epoch_ranges(df_tc)

    epochs_order = ["E1_low_entropy_baseline_1", "E2_high_entropy_plateau", "E3_low_entropy_baseline_2"]
    fig, axes = plt.subplots(1, 2, figsize=(10.5, 3.6))

    # Panel A: I_mip_norm over time
    ax = axes[0]
    epoch_colors = {
        "E1_low_entropy_baseline_1": (0.80, 0.90, 1.00, 0.25),
        "E2_high_entropy_plateau": (1.00, 0.85, 0.85, 0.25),
        "E3_low_entropy_baseline_2": (0.80, 0.90, 1.00, 0.25),
    }
    for epoch, xmin, xmax in ranges:
        if epoch not in epoch_colors or xmin == xmax:
            continue
        ax.axvspan(xmin, xmax, color=epoch_colors[epoch])

    ax.plot(df_mip["tick_center"].to_numpy(), df_mip["I_mip_norm"].to_numpy(), linewidth=1.6)
    ax.set_title("MIP integration (normalized) over time")
    ax.set_xlabel("tick_center")
    ax.set_ylabel("I_mip_norm")
    ax.grid(True, alpha=0.25)

    # Panel B: singleton variable counts (stacked bars)
    ax = axes[1]
    df_s = df_single.set_index("epoch").reindex(epochs_order)
    vars_cols = [c for c in df_s.columns if c != "epoch"]

    bottom = np.zeros(len(epochs_order), dtype=float)
    x_idx = np.arange(len(epochs_order))
    for col in vars_cols:
        vals = df_s[col].to_numpy(dtype=float)
        ax.bar(x_idx, vals, bottom=bottom, label=col)
        bottom += vals

    ax.set_xticks(x_idx)
    ax.set_xticklabels([e.replace("_", " ") for e in epochs_order], rotation=20)
    ax.set_title("MIP singleton variable frequency")
    ax.set_ylabel("count (windows)")
    ax.grid(True, axis="y", alpha=0.25)
    ax.legend(fontsize=8, frameon=False)

    fig.tight_layout()
    fig.savefig(outpath, dpi=200)
    plt.close(fig)


# -----------------------------
# Main
# -----------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--upstream-dir", type=str, default="upstream_packages")
    ap.add_argument("--out-dir", type=str, default="derived_artifacts")
    ap.add_argument("--paper-fig-dir", type=str, default="paper_figures")
    ap.add_argument("--manifest-path", type=str, default="SHA256_MANIFEST.json")
    args = ap.parse_args()

    upstream = Path(args.upstream_dir)
    out_dir = Path(args.out_dir)
    fig_dir = out_dir / "figures"
    tab_dir = out_dir / "tables"
    paper_fig_dir = Path(args.paper_fig_dir)

    fig_dir.mkdir(parents=True, exist_ok=True)
    tab_dir.mkdir(parents=True, exist_ok=True)
    paper_fig_dir.mkdir(parents=True, exist_ok=True)

    tables_zip = upstream / "tables.zip"
    cons_zip = upstream / "consciousness_package.zip"
    regen_zip = upstream / "regenerated_missing_figures.zip"

    if not tables_zip.exists():
        raise FileNotFoundError(f"Missing: {tables_zip}")
    if not cons_zip.exists():
        raise FileNotFoundError(f"Missing: {cons_zip}")
    if not regen_zip.exists():
        raise FileNotFoundError(f"Missing: {regen_zip}")

    # --- load CSVs from tables.zip ---
    with zipfile.ZipFile(tables_zip, "r") as z:
        df_tc = pd.read_csv(z.open("tables/tc_dtc_o/window_TC_DTC_O.csv"))
        df_mip = pd.read_csv(z.open("tables/mip/mip_integration_timeseries.csv"))
        df_single = pd.read_csv(z.open("tables/mip/mip_singleton_counts_by_epoch.csv"))

    # basic integrity: O = TC - DTC
    resid = (df_tc["TC"] - df_tc["DTC"] - df_tc["O"]).to_numpy()
    resid_max = float(np.max(np.abs(resid)))
    if resid_max > 1e-9:
        raise RuntimeError(f"Identity check failed: max|TC-DTC-O|={resid_max:g}")

    # --- load tick-level entropy to compute window means ---
    with zipfile.ZipFile(cons_zip, "r") as z:
        df_core = pd.read_csv(z.open("data/timeseries_core.csv"))
    if "connectome_entropy" not in df_core.columns:
        raise RuntimeError("timeseries_core.csv missing connectome_entropy")

    half = 250  # assumes 500-tick windows centered at tick_center (matches typical construction)
    ent = df_core["connectome_entropy"].to_numpy(dtype=float)
    ent_win = []
    for c in df_tc["tick_center"].to_numpy(dtype=int):
        start = max(0, int(c - half))
        end = min(len(ent), int(c + half))
        ent_win.append(float(np.mean(ent[start:end])))
    df_tc["entropy_window_mean"] = ent_win

    # --- derived tables ---
    df_tc["epoch_group"] = df_tc["epoch"].replace({
        "E1_low_entropy_baseline_1": "baseline",
        "E3_low_entropy_baseline_2": "baseline",
        "E2_high_entropy_plateau": "plateau",
        "E0_initial_high_entropy": "init",
    })

    epoch_stats = df_tc.groupby("epoch")[["TC", "DTC", "O", "entropy_window_mean"]].agg(["mean", "std", "count"])
    epoch_stats.columns = ["_".join(col) for col in epoch_stats.columns]
    epoch_stats.reset_index().to_csv(tab_dir / "table_epoch_stats_by_epoch.csv", index=False)

    def cohens_d(x, y) -> float:
        x = np.asarray(x, dtype=float)
        y = np.asarray(y, dtype=float)
        x = x[np.isfinite(x)]
        y = y[np.isfinite(y)]
        nx = len(x)
        ny = len(y)
        sx = np.var(x, ddof=1)
        sy = np.var(y, ddof=1)
        sp = ((nx - 1) * sx + (ny - 1) * sy) / (nx + ny - 2)
        return float((np.mean(x) - np.mean(y)) / np.sqrt(sp))

    baseline = df_tc[df_tc["epoch_group"] == "baseline"]
    plateau = df_tc[df_tc["epoch_group"] == "plateau"]

    effects = pd.DataFrame({
        "metric": ["TC", "DTC", "O", "entropy_window_mean"],
        "mean_baseline": [baseline[m].mean() for m in ["TC", "DTC", "O", "entropy_window_mean"]],
        "mean_plateau": [plateau[m].mean() for m in ["TC", "DTC", "O", "entropy_window_mean"]],
        "cohens_d_baseline_minus_plateau": [cohens_d(baseline[m], plateau[m]) for m in ["TC", "DTC", "O", "entropy_window_mean"]],
        "n_baseline": [len(baseline)] * 4,
        "n_plateau": [len(plateau)] * 4,
    })
    effects.to_csv(tab_dir / "table_effect_sizes_baseline_vs_plateau.csv", index=False)

    corrs = pd.DataFrame({
        "metric": ["TC", "DTC", "O"],
        "pearson_r": [float(np.corrcoef(df_tc["entropy_window_mean"], df_tc[m])[0, 1]) for m in ["TC", "DTC", "O"]],
    })
    corrs.to_csv(tab_dir / "table_entropy_correlations.csv", index=False)

    neg_frac = (
        df_tc[df_tc["epoch_group"].isin(["baseline", "plateau"])]
        .groupby("epoch_group")
        .apply(lambda d: float(np.mean((d["O"] < 0).to_numpy(dtype=float))))
        .reset_index(name="fraction_O_negative")
    )
    neg_frac.to_csv(tab_dir / "table_negative_O_fraction.csv", index=False)

    df_single.to_csv(tab_dir / "table_mip_singleton_counts_by_epoch.csv", index=False)

    # clean MIP
    df_mip_clean = df_mip[np.isfinite(df_mip["I_mip"]) & np.isfinite(df_mip["I_mip_norm"]) & np.isfinite(df_mip["tick_center"])].copy()
    mip_small_side_dist = (
        df_mip_clean.groupby("epoch")["mip_small_side"]
        .value_counts()
        .unstack(fill_value=0)
        .reset_index()
    )
    mip_small_side_dist.to_csv(tab_dir / "table_mip_small_side_distribution.csv", index=False)

    # --- figures ---
    plot_timeseries_with_epochs(df_tc, "O", "O (nats)", "O-information across window centers", fig_dir / "fig1_O_information_timeseries.png")
    plot_timeseries_with_epochs(df_tc, "TC", "TC (nats)", "Total correlation (TC) across window centers", fig_dir / "fig2_TC_timeseries.png")
    plot_boxplots_tc_o(df_tc, fig_dir / "fig3_TC_O_boxplots_by_epoch.png")
    plot_entropy_scatter(df_tc, fig_dir / "fig4_entropy_scatter_TC_O.png")
    plot_mip_summary(df_tc, df_mip_clean, df_single, fig_dir / "fig5_MIP_integration_and_singletons.png")

    # Supplementary dashboard heatmaps are copied from regenerated_missing_figures.zip
    with zipfile.ZipFile(regen_zip, "r") as z:
        for src, dest in [
            ("consciousness_metrics_dashboard_heatmap.png", "figS1_dashboard_heatmap.png"),
            ("consciousness_metrics_dashboard_heatmap_v2.png", "figS2_dashboard_heatmap_v2.png"),
        ]:
            b = z.read(src)
            (fig_dir / dest).write_bytes(b)

    # --- copy to paper_figures (convenience) ---
    for p in fig_dir.glob("*.png"):
        (paper_fig_dir / p.name).write_bytes(p.read_bytes())

    # --- hash manifest over bundle root (assumed to be cwd parent) ---
    # If caller wants a narrower scope, they can call write_sha256_manifest manually.
    bundle_root = Path(".").resolve()
    write_sha256_manifest(bundle_root, Path(args.manifest_path))

    print("OK: derived artifacts regenerated.")
    print(f"Identity residual max |TC-DTC-O| = {resid_max:g}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
