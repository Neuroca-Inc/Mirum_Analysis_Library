#!/usr/bin/env python3
"""Reproduce figures/tables for the paper:
Phase Transitions and Metastable Regimes in Real Time Cognitive Connectomes

This script is intentionally dependency-light and runs offline.
It regenerates the derived figures (and key summary tables) from the CSV artifacts
bundled with the paper package.

Usage:
    python scripts/reproduce_phase_transitions.py --tables tables --figures figures_out

Outputs:
    figures_out/fig3_dwell_duration_hist_fullrun.png
    figures_out/fig4_te_top_edges.png
    figures_out/fig5_free_energy_landscape_blood_meridian.png
    figures_out/fig6_crossrun_order_parameter_plane.png
    tables_out/dwell_stats_fullrun.csv
    tables_out/te_top_edges_lag0.csv
    tables_out/free_energy_well_centers_blood_meridian.csv
"""

import argparse
import os
import sys

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt

from sklearn.neighbors import KernelDensity
from sklearn.cluster import KMeans


def _require(path: str) -> None:
    if not os.path.exists(path):
        raise FileNotFoundError(path)


def dwell_histogram(dwell_csv: str, out_png: str, out_stats_csv: str) -> None:
    df = pd.read_csv(dwell_csv)
    required = {'cluster','duration_ticks'}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns in dwell CSV: {missing}")

    stats = []
    for c in sorted(df['cluster'].unique()):
        vals = df.loc[df['cluster']==c,'duration_ticks'].to_numpy(dtype=float)
        stats.append({
            'cluster': int(c),
            'n_segments': int(len(vals)),
            'duration_mean': float(np.mean(vals)) if len(vals) else float('nan'),
            'duration_median': float(np.median(vals)) if len(vals) else float('nan'),
            'duration_min': float(np.min(vals)) if len(vals) else float('nan'),
            'duration_max': float(np.max(vals)) if len(vals) else float('nan'),
            'duration_total': float(np.sum(vals)) if len(vals) else float('nan'),
        })
    pd.DataFrame(stats).to_csv(out_stats_csv, index=False)

    plt.figure(figsize=(6.5,4.2))
    durations = df['duration_ticks'].to_numpy(dtype=float)
    bins = np.geomspace(max(1.0, np.min(durations)), np.max(durations), 12)
    for c in sorted(df['cluster'].unique()):
        vals = df.loc[df['cluster']==c,'duration_ticks'].to_numpy(dtype=float)
        plt.hist(vals, bins=bins, alpha=0.6, label=f"state {int(c)}")
    plt.xscale('log')
    plt.xlabel('dwell duration (ticks, log scale)')
    plt.ylabel('count of dwell segments')
    plt.title('Dwell-duration distribution by metastable state (full run)')
    plt.legend(frameon=False)
    plt.tight_layout()
    plt.savefig(out_png, dpi=200)
    plt.close()


def te_top_edges(te_csv: str, out_png: str, out_table_csv: str, topk: int = 20) -> None:
    df = pd.read_csv(te_csv)
    required = {'X','Y','lag','te_bits'}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Missing columns in TE CSV: {missing}")

    df0 = df[df['lag']==0].copy()
    df0 = df0.sort_values('te_bits', ascending=False).head(topk)
    df0.to_csv(out_table_csv, index=False)

    plt.figure(figsize=(7.2,5.2))
    labels = [f"{r.X} → {r.Y}" for _, r in df0.iloc[::-1].iterrows()]
    values = df0['te_bits'].iloc[::-1].to_numpy()
    plt.barh(range(len(values)), values)
    plt.yticks(range(len(values)), labels, fontsize=8)
    plt.xlabel('transfer entropy (bits)')
    plt.title(f'Top {topk} lag-0 directed information links (status1k)')
    plt.tight_layout()
    plt.savefig(out_png, dpi=200)
    plt.close()


def free_energy_landscape(snapshot_metrics_csv: str, out_png: str, out_centers_csv: str) -> None:
    df = pd.read_csv(snapshot_metrics_csv)

    # support both naming conventions
    if 'nnz' in df.columns:
        nnz = df['nnz'].to_numpy(dtype=float)
    elif 'nnz_edges' in df.columns:
        nnz = df['nnz_edges'].to_numpy(dtype=float)
    else:
        raise ValueError('snapshot metrics must include nnz or nnz_edges')

    if 'deg_gini_out' in df.columns:
        gini = df['deg_gini_out'].to_numpy(dtype=float)
    elif 'gini_out' in df.columns:
        gini = df['gini_out'].to_numpy(dtype=float)
    elif 'gini_out_degree' in df.columns:
        gini = df['gini_out_degree'].to_numpy(dtype=float)
    else:
        raise ValueError('snapshot metrics must include a gini column')

    X = np.vstack([nnz, gini]).T
    mu = X.mean(axis=0)
    sigma = X.std(axis=0)
    Xz = (X - mu) / sigma

    kde = KernelDensity(kernel='gaussian', bandwidth=0.25)
    kde.fit(Xz)

    nnz_grid = np.linspace(np.min(nnz), np.max(nnz), 120)
    g_grid = np.linspace(np.min(gini), np.max(gini), 120)
    NNZ, GG = np.meshgrid(nnz_grid, g_grid)
    grid = np.vstack([NNZ.ravel(), GG.ravel()]).T
    grid_z = (grid - mu) / sigma
    logp = kde.score_samples(grid_z)
    P = np.exp(logp).reshape(NNZ.shape)
    F = -np.log(P + 1e-12)
    F = F - np.min(F)

    kmeans = KMeans(n_clusters=2, random_state=0, n_init=20).fit(Xz)
    centers = kmeans.cluster_centers_ * sigma + mu
    centers_df = pd.DataFrame(centers, columns=['nnz_center','gini_center'])
    centers_df.insert(0, 'cluster', [0,1])
    centers_df.to_csv(out_centers_csv, index=False)

    plt.figure(figsize=(6.4,4.8))
    im = plt.contourf(NNZ, GG, F, levels=25)
    plt.colorbar(im, label='free energy (a.u.)')
    plt.scatter(nnz, gini, s=10, alpha=0.6, edgecolors='none')
    plt.scatter(centers[:,0], centers[:,1], s=80, marker='x')
    for i,(cx,cy) in enumerate(centers):
        plt.text(cx, cy, f"  C{i}", va='center', fontsize=9)
    plt.xlabel('active edges nnz')
    plt.ylabel('out-degree gini')
    plt.title('Free-energy proxy landscape (replication run)')
    plt.tight_layout()
    plt.savefig(out_png, dpi=200)
    plt.close()


def crossrun_plane(fullrun_snapshot_metrics_csv: str,
                   wells_fullrun_csv: str,
                   blood_snapshot_metrics_csv: str,
                   geometry_summary_csv: str,
                   out_png: str) -> None:
    full = pd.read_csv(fullrun_snapshot_metrics_csv)
    wells = pd.read_csv(wells_fullrun_csv)
    blood = pd.read_csv(blood_snapshot_metrics_csv)
    geo = pd.read_csv(geometry_summary_csv)

    plt.figure(figsize=(6.6,4.8))
    plt.scatter(full['nnz'], full['gini_out'], s=8, alpha=0.15, label='full run snapshots (N=1000)')
    plt.scatter(blood['nnz'], blood['deg_gini_out'], s=18, alpha=0.8, label='Blood Meridian snapshots (N=1000)')
    plt.scatter(geo['E'], geo['gini_out_degree'], s=35, marker='s', alpha=0.9, label='projection-map snapshots (N=1000)')
    plt.scatter(wells['nnz_center'], wells['gini_center'], s=120, marker='x', label='full-run well centers')
    for _, r in wells.iterrows():
        try:
            c = int(r['cluster'])
        except Exception:
            c = r['cluster']
        plt.text(r['nnz_center'], r['gini_center'], f"  well {c}", fontsize=9, va='center')
    plt.xlabel('active edges nnz')
    plt.ylabel('out-degree gini')
    plt.title('Order-parameter plane across three independent runs (N=1000)')
    plt.legend(frameon=False, fontsize=8)
    plt.tight_layout()
    plt.savefig(out_png, dpi=200)
    plt.close()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument('--tables', default='tables', help='Directory containing CSV artifacts')
    ap.add_argument('--figures', default='figures_reproduced', help='Output directory for regenerated figures')
    ap.add_argument('--tables_out', default=None, help='Optional output directory for regenerated tables (defaults to --figures)')
    args = ap.parse_args()

    tables_dir = args.tables
    figs_dir = args.figures
    tables_out = args.tables_out or args.figures

    os.makedirs(figs_dir, exist_ok=True)
    os.makedirs(tables_out, exist_ok=True)

    dwell_csv = os.path.join(tables_dir, 'bistability_dwell_runs_fullrun.csv')
    te_csv = os.path.join(tables_dir, 'te_network_lag0_status1k.csv')
    blood_csv = os.path.join(tables_dir, 'snapshot_metrics_blood_meridian.csv')
    fullrun_csv = os.path.join(tables_dir, 'snapshot_metrics_fullrun.csv')
    wells_csv = os.path.join(tables_dir, 'free_energy_wells_fullrun.csv')
    geo_csv = os.path.join(tables_dir, 'connectome_geometry_summary_across_snapshots.csv')

    for p in [dwell_csv, te_csv, blood_csv, fullrun_csv, wells_csv, geo_csv]:
        _require(p)

    dwell_histogram(
        dwell_csv=dwell_csv,
        out_png=os.path.join(figs_dir, 'fig3_dwell_duration_hist_fullrun.png'),
        out_stats_csv=os.path.join(tables_out, 'dwell_stats_fullrun.csv'),
    )
    te_top_edges(
        te_csv=te_csv,
        out_png=os.path.join(figs_dir, 'fig4_te_top_edges.png'),
        out_table_csv=os.path.join(tables_out, 'te_top_edges_lag0.csv'),
        topk=20,
    )
    free_energy_landscape(
        snapshot_metrics_csv=blood_csv,
        out_png=os.path.join(figs_dir, 'fig5_free_energy_landscape_blood_meridian.png'),
        out_centers_csv=os.path.join(tables_out, 'free_energy_well_centers_blood_meridian.csv'),
    )
    crossrun_plane(
        fullrun_snapshot_metrics_csv=fullrun_csv,
        wells_fullrun_csv=wells_csv,
        blood_snapshot_metrics_csv=blood_csv,
        geometry_summary_csv=geo_csv,
        out_png=os.path.join(figs_dir, 'fig6_crossrun_order_parameter_plane.png'),
    )

    print('OK')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
