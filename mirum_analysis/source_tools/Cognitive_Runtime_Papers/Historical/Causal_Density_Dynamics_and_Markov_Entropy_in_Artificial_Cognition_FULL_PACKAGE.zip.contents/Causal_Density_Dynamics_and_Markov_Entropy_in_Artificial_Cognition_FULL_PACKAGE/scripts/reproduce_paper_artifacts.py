#!/usr/bin/env python3
"""
Reproduce paper artifacts for:

  Causal Density Dynamics and Markov Entropy in Artificial Cognition

This script regenerates:
- Granger causal density bar plot (α=0.01)
- Granger significance heatmaps (E1/E2/E3) at α=0.01
- Causal density sensitivity curve over α (from p-value matrices)
- Edge-drop matrix (edges present in E1 but absent in E2 at α=0.01)
- E2 in/out-degree profile (α=0.01)
- Macrostate Markov entropy metrics plot
- Macrostate stationary distribution plots (E1/E2/E3)
- Causal density vs stationary entropy scatter
- (Optional) copies a provided topic/regime heatmap from the upstream crossdomain package
- Derived CSV tables summarizing edge counts, stable edges, degrees, and edge drops

Designed to run from the bundle root after unzip.

Example:
  python scripts/reproduce_paper_artifacts.py \
    --tables_zip upstream_packages/tables.zip \
    --crossdomain_zip upstream_packages/vdm_crossdomain_patterns_analysis.zip \
    --figures_out reproduced_figures \
    --tables_out reproduced_tables
"""
from __future__ import annotations

import argparse
import hashlib
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def save_sig_heatmap(csv_path: Path, out_png: Path, title: str) -> None:
    sig = pd.read_csv(csv_path, index_col=0)
    mat = sig.values.astype(float)
    labels = sig.columns.tolist()

    fig, ax = plt.subplots(figsize=(5.2, 4.6))
    ax.imshow(mat, aspect="equal", vmin=0, vmax=1)

    ax.set_xticks(np.arange(len(labels)))
    ax.set_yticks(np.arange(len(labels)))
    ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.set_yticklabels(labels)

    ax.set_xlabel("Target (predicted) variable")
    ax.set_ylabel("Source (predictor) variable")
    ax.set_title(title, fontsize=10)

    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            if i == j:
                continue
            ax.text(j, i, int(mat[i, j]), ha="center", va="center", fontsize=9)

    fig.tight_layout()
    fig.savefig(out_png, dpi=300)
    plt.close(fig)


def save_stationary_bar(csv_path: Path, out_png: Path, title: str) -> None:
    df = pd.read_csv(csv_path)
    df = df.sort_values("pi", ascending=False)

    fig, ax = plt.subplots(figsize=(6.0, 3.0))
    ax.bar(np.arange(len(df)), df["pi"].values)
    ax.set_xticks(np.arange(len(df)))
    ax.set_xticklabels(df["state"].tolist(), rotation=45, ha="right")
    ax.set_ylabel("Stationary probability π")
    ax.set_ylim(0, 1.05)
    ax.set_title(title, fontsize=10)

    for i, v in enumerate(df["pi"].values):
        ax.text(i, v + 0.02, f"{v:.3f}", ha="center", va="bottom", fontsize=8)

    fig.tight_layout()
    fig.savefig(out_png, dpi=300)
    plt.close(fig)


def edges_from_sig(sig: pd.DataFrame) -> set[Tuple[str, str]]:
    edges: set[Tuple[str, str]] = set()
    for src in sig.index:
        for tgt in sig.columns:
            if src == tgt:
                continue
            if int(sig.loc[src, tgt]) == 1:
                edges.add((src, tgt))
    return edges


def degree_summary(sig: pd.DataFrame) -> pd.DataFrame:
    outdeg = sig.sum(axis=1)
    indeg = sig.sum(axis=0)
    return pd.DataFrame({"outdeg": outdeg, "indeg": indeg})


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--tables_zip", type=str, required=True, help="Path to tables.zip")
    ap.add_argument("--crossdomain_zip", type=str, required=False, default=None,
                    help="Path to vdm_crossdomain_patterns_analysis.zip (optional)")
    ap.add_argument("--figures_out", type=str, required=True, help="Output directory for reproduced figures")
    ap.add_argument("--tables_out", type=str, required=True, help="Output directory for reproduced tables")
    ap.add_argument("--manifest_out", type=str, required=False, default=None,
                    help="Optional path to write a SHA256 manifest JSON for reproduced outputs")
    args = ap.parse_args()

    tables_zip = Path(args.tables_zip)
    if not tables_zip.exists():
        raise FileNotFoundError(f"tables_zip not found: {tables_zip}")

    figures_out = Path(args.figures_out)
    tables_out = Path(args.tables_out)
    figures_out.mkdir(parents=True, exist_ok=True)
    tables_out.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as td:
        td_path = Path(td)

        # Extract tables.zip
        with zipfile.ZipFile(tables_zip, "r") as z:
            z.extractall(td_path)

        granger_dir = td_path / "tables" / "granger"
        macro_dir = td_path / "tables" / "macro_state"

        # ---------- Load Granger matrices ----------
        cd_csv = granger_dir / "granger_fast_causal_density_by_epoch.csv"
        cd = pd.read_csv(cd_csv)

        sig_E1 = pd.read_csv(granger_dir / "granger_fast_sig_E1_low_entropy_baseline_1.csv", index_col=0)
        sig_E2 = pd.read_csv(granger_dir / "granger_fast_sig_E2_high_entropy_plateau.csv", index_col=0)
        sig_E3 = pd.read_csv(granger_dir / "granger_fast_sig_E3_low_entropy_baseline_2.csv", index_col=0)

        # ---------- Granger: causal density bar (α=0.01) ----------
        epochs = cd["epoch"].tolist()
        vals = cd["causal_density_alpha0.01"].values

        fig, ax = plt.subplots(figsize=(6.2, 3.4))
        x = np.arange(len(epochs))
        bars = ax.bar(x, vals)
        ax.set_xticks(x)
        ax.set_xticklabels([e.replace("_", "\n") for e in epochs], fontsize=8)
        ax.set_ylabel("Causal density (fraction of significant directed edges)")
        ax.set_ylim(0, 1.0)
        ax.set_title("Fast Granger causal density by epoch (lag p=5, α=0.01)")
        for rect, v in zip(bars, vals):
            ax.text(rect.get_x() + rect.get_width() / 2, rect.get_height() + 0.02,
                    f"{v:.3f}", ha="center", va="bottom", fontsize=9)
        fig.tight_layout()
        fig.savefig(figures_out / "granger_fast_causal_density_bar.png", dpi=300)
        plt.close(fig)

        # ---------- Granger: sig heatmaps ----------
        save_sig_heatmap(
            granger_dir / "granger_fast_sig_E1_low_entropy_baseline_1.csv",
            figures_out / "granger_fast_sig_heatmap_E1_low_entropy_baseline_1.png",
            "Granger significance matrix: E1 low-entropy baseline (α=0.01, p=5)",
        )
        save_sig_heatmap(
            granger_dir / "granger_fast_sig_E2_high_entropy_plateau.csv",
            figures_out / "granger_fast_sig_heatmap_E2_high_entropy_plateau.png",
            "Granger significance matrix: E2 high-entropy plateau (α=0.01, p=5)",
        )
        save_sig_heatmap(
            granger_dir / "granger_fast_sig_E3_low_entropy_baseline_2.csv",
            figures_out / "granger_fast_sig_heatmap_E3_low_entropy_baseline_2.png",
            "Granger significance matrix: E3 low-entropy baseline (α=0.01, p=5)",
        )

        # ---------- Sensitivity: causal density vs α (from p-values) ----------
        pval_paths = {
            "E1": granger_dir / "granger_fast_pvals_E1_low_entropy_baseline_1.csv",
            "E2": granger_dir / "granger_fast_pvals_E2_high_entropy_plateau.csv",
            "E3": granger_dir / "granger_fast_pvals_E3_low_entropy_baseline_2.csv",
        }
        alphas = np.array([0.05, 0.02, 0.01, 0.005, 0.002, 0.001])
        fig, ax = plt.subplots(figsize=(6.2, 3.6))
        for label, ppath in pval_paths.items():
            pvals = pd.read_csv(ppath, index_col=0)
            n = pvals.shape[0]
            total = n * (n - 1)
            arr = pvals.values
            mask = ~np.eye(n, dtype=bool)
            pv = arr[mask]
            dens = np.array([(pv < a).sum() / total for a in alphas], dtype=float)
            ax.plot(alphas, dens, marker="o", label=label)
        ax.set_xscale("log")
        ax.invert_xaxis()
        ax.set_xlabel("Significance level α (log scale)")
        ax.set_ylabel("Causal density")
        ax.set_ylim(0, 1.0)
        ax.set_title("Causal density sensitivity to significance threshold α")
        ax.legend(title="Epoch", fontsize=8)
        fig.tight_layout()
        fig.savefig(figures_out / "granger_causal_density_alpha_sweep.png", dpi=300)
        plt.close(fig)

        # ---------- Edge drops: E1 present but E2 absent ----------
        drop_mat = ((sig_E1 == 1) & (sig_E2 == 0)).astype(int)
        np.fill_diagonal(drop_mat.values, 0)
        drop_mat.to_csv(tables_out / "granger_edge_drops_E1_minus_E2.csv")

        # Plot drop heatmap
        labels = drop_mat.columns.tolist()
        mat = drop_mat.values.astype(float)
        fig, ax = plt.subplots(figsize=(5.2, 4.6))
        ax.imshow(mat, aspect="equal", vmin=0, vmax=1)
        ax.set_xticks(np.arange(len(labels)))
        ax.set_yticks(np.arange(len(labels)))
        ax.set_xticklabels(labels, rotation=45, ha="right")
        ax.set_yticklabels(labels)
        ax.set_xlabel("Target")
        ax.set_ylabel("Source")
        ax.set_title("Edges present in E1 but absent in E2 (drops)", fontsize=10)
        for i in range(mat.shape[0]):
            for j in range(mat.shape[1]):
                if i == j:
                    continue
                if mat[i, j] > 0:
                    ax.text(j, i, "1", ha="center", va="center", fontsize=9)
        fig.tight_layout()
        fig.savefig(figures_out / "granger_edge_drops_E1_minus_E2.png", dpi=300)
        plt.close(fig)

        # ---------- Degree profile (E2) ----------
        deg_E2 = degree_summary(sig_E2)
        fig, ax = plt.subplots(figsize=(6.0, 3.2))
        x = np.arange(len(labels))
        width = 0.38
        ax.bar(x - width / 2, deg_E2.loc[labels, "outdeg"], width, label="out-degree")
        ax.bar(x + width / 2, deg_E2.loc[labels, "indeg"], width, label="in-degree")
        ax.set_xticks(x)
        ax.set_xticklabels(labels, rotation=45, ha="right")
        ax.set_ylabel("Count (significant edges)")
        ax.set_title("E2 degree profile (α=0.01): sinks vs sources")
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(figures_out / "granger_degree_profile_E2.png", dpi=300)
        plt.close(fig)

        # ---------- Markov entropy metrics ----------
        me_csv = macro_dir / "macro_state_markov_entropy_metrics.csv"
        me = pd.read_csv(me_csv)

        fig, ax = plt.subplots(figsize=(6.2, 3.6))
        x = np.arange(len(me))
        width = 0.36
        ax.bar(x - width / 2, me["H_stationary_bits"], width, label="Stationary entropy H(π) [bits]")
        ax.bar(x + width / 2, me["H_rate_bits"], width, label="Entropy rate H_rate [bits/step]")
        ax.set_xticks(x)
        ax.set_xticklabels([e.replace("_", "\n") for e in me["epoch"]], fontsize=8)
        ax.set_ylabel("Bits")
        ax.set_title("Macrostate Markov entropy metrics by epoch")
        ax.legend(fontsize=8, loc="upper right")
        fig.tight_layout()
        fig.savefig(figures_out / "macro_state_markov_entropy_metrics.png", dpi=300)
        plt.close(fig)

        # ---------- Macrostate stationary distributions ----------
        save_stationary_bar(
            macro_dir / "macro_state_stationary_E1_low_entropy_baseline_1.csv",
            figures_out / "macro_state_stationary_E1_low_entropy_baseline_1.png",
            "Macrostate stationary distribution π: E1 low-entropy baseline",
        )
        save_stationary_bar(
            macro_dir / "macro_state_stationary_E2_high_entropy_plateau.csv",
            figures_out / "macro_state_stationary_E2_high_entropy_plateau.png",
            "Macrostate stationary distribution π: E2 high-entropy plateau",
        )
        save_stationary_bar(
            macro_dir / "macro_state_stationary_E3_low_entropy_baseline_2.csv",
            figures_out / "macro_state_stationary_E3_low_entropy_baseline_2.png",
            "Macrostate stationary distribution π: E3 low-entropy baseline",
        )

        # ---------- Scatter: causal density vs stationary entropy ----------
        merged = pd.merge(cd, me, on="epoch")

        fig, ax = plt.subplots(figsize=(5.0, 3.6))
        ax.scatter(merged["H_stationary_bits"], merged["causal_density_alpha0.01"])
        for _, row in merged.iterrows():
            ax.text(row["H_stationary_bits"] + 0.02, row["causal_density_alpha0.01"] + 0.02,
                    row["epoch"].split("_")[0], fontsize=9)
        ax.set_xlabel("Stationary macrostate entropy H(π) [bits]")
        ax.set_ylabel("Causal density (α=0.01)")
        ax.set_title("Causal density vs. macrostate stationary entropy (3 epochs)")
        ax.set_xlim(0, float(max(merged["H_stationary_bits"]) * 1.15))
        ax.set_ylim(0, 1.0)
        fig.tight_layout()
        fig.savefig(figures_out / "causal_density_vs_stationary_entropy.png", dpi=300)
        plt.close(fig)

        # ---------- Optional: topic/regime heatmap copy ----------
        if args.crossdomain_zip is not None:
            cross_zip = Path(args.crossdomain_zip)
            if cross_zip.exists():
                with zipfile.ZipFile(cross_zip, "r") as z:
                    try:
                        z.extract("topic_counts_by_regime_heatmap_sampled.png", td_path)
                        src = td_path / "topic_counts_by_regime_heatmap_sampled.png"
                        shutil.copy(src, figures_out / "topic_counts_by_regime_heatmap_sampled.png")
                    except KeyError:
                        pass

        # ---------- Derived tables ----------
        total_edges = int(sig_E1.size - sig_E1.shape[0])  # n^2 - n
        edge_counts = {
            "E1_low_entropy_baseline_1": int(sig_E1.values.sum()),
            "E2_high_entropy_plateau": int(sig_E2.values.sum()),
            "E3_low_entropy_baseline_2": int(sig_E3.values.sum()),
        }
        cd_out = cd.copy()
        cd_out["n_vars"] = int(sig_E1.shape[0])
        cd_out["sig_edges"] = cd_out["epoch"].map(edge_counts)
        cd_out["total_edges"] = total_edges
        cd_out.to_csv(tables_out / "table1_granger_causal_density.csv", index=False)

        me.to_csv(tables_out / "table2_macro_state_markov_entropy.csv", index=False)

        edges1 = edges_from_sig(sig_E1)
        edges2 = edges_from_sig(sig_E2)
        edges3 = edges_from_sig(sig_E3)
        common = edges1 & edges2 & edges3
        core_edges = pd.DataFrame(sorted(list(common)), columns=["src", "tgt"])
        core_edges.to_csv(tables_out / "table3_granger_edges_core_across_epochs.csv", index=False)

        drops = pd.DataFrame(sorted(list(edges1 - edges2)), columns=["src", "tgt"])
        drops.to_csv(tables_out / "table3_granger_edges_present_E1_absent_E2.csv", index=False)

        deg_all = []
        for epoch, sig in [("E1", sig_E1), ("E2", sig_E2), ("E3", sig_E3)]:
            deg = degree_summary(sig).copy()
            deg["var"] = deg.index
            deg["epoch"] = epoch
            deg_all.append(deg.reset_index(drop=True))
        pd.concat(deg_all, ignore_index=True).to_csv(tables_out / "table4_granger_in_out_degree_by_epoch.csv", index=False)

    # Optional: SHA256 manifest for reproduced outputs
    if args.manifest_out is not None:
        manifest: Dict[str, str] = {}
        for base in [figures_out, tables_out]:
            for path in sorted(base.rglob("*")):
                if path.is_file():
                    rel = str(path.relative_to(Path.cwd()))
                    manifest[rel] = sha256_file(path)
        out_path = Path(args.manifest_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        import json
        out_path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
