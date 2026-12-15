#!/usr/bin/env python3
"""Read-only recovery/audit for Lietz Integration-Segregation Balance package.

Usage:
  python mirum_isb_recover.py --archive 'Integration_Segregation_Balance_Lietz(1).zip' --out-dir ./mirum_isb_audit --reproduce

This script does NOT modify the original archive, cognitive runtime, or engrams.
It assembles the originally expected input ZIP layout from data actually shipped
inside the archive, then optionally runs the included historical reproducer.
It checks the shipped DERIVED tables; it does not reconstruct the original
TC/DTC/O or MIP estimators from raw runtime telemetry.

Requires Python 3 plus numpy/pandas, and matplotlib when --reproduce is used.
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import subprocess
import sys
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd


def digest(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def archive_member(z: zipfile.ZipFile, prefix: str, rel: str) -> bytes:
    return z.read(prefix + rel)


def validate_manifest(z: zipfile.ZipFile, prefix: str) -> dict:
    entries = set(z.namelist())
    m = json.loads(archive_member(z, prefix, 'PROVENANCE_manifest.json'))
    mismatches = []
    matching = 0
    for rec in m['files']:
        rel = rec['path']
        if prefix + rel not in entries:
            mismatches.append({'path': rel, 'issue': 'missing'})
            continue
        b = archive_member(z, prefix, rel)
        actual_sha = digest(b)
        if actual_sha != rec['sha256'] or len(b) != rec['size']:
            mismatches.append({'path': rel, 'issue': 'hash_or_size_mismatch',
                               'size_expected': rec['size'], 'size_actual': len(b),
                               'sha256_expected': rec['sha256'], 'sha256_actual': actual_sha})
        else:
            matching += 1
    return {'listed_count': len(m['files']), 'matching_count': matching, 'issues': mismatches}


def audit_metrics(z: zipfile.ZipFile, prefix: str) -> dict:
    def df(rel: str) -> pd.DataFrame:
        return pd.read_csv(io.BytesIO(archive_member(z, prefix, rel)), low_memory=False)

    measures = df('tables/tc_dtc_o/window_TC_DTC_O.csv')
    partitions = df('tables/mip/mip_integration_timeseries.csv')
    singletons = df('tables/mip/mip_singleton_counts_by_epoch.csv')
    ticks = df('tables/ticks/unified_tick_table.csv')
    comp = measures.assign(negative_O=measures['O'] < 0).groupby('epoch', sort=False)
    epoch = []
    for name, g in comp:
        epoch.append({'epoch': name, 'n_windows': len(g), 'TC_mean_nats': float(g['TC'].mean()),
                      'DTC_mean_nats': float(g['DTC'].mean()), 'O_mean_nats': float(g['O'].mean()),
                      'O_negative_windows': int(g['negative_O'].sum())})
    base_mask = measures['epoch'].str.contains('baseline')
    plateau_mask = measures['epoch'].str.contains('plateau')
    overlap_offsets = []
    step = np.unique(np.diff(measures['tick_center'].to_numpy()))
    if len(step) != 1 or step[0] <= 0:
        raise ValueError('Irregular legacy window centers; report window overlap explicitly')
    # 500-ROW windows are stated in bundled README. This is a row-indexed instrument;
    # the legacy `t` column is NOT a guaranteed unique endogenous update coordinate.
    window_rows = 500
    if window_rows % int(step[0]) != 0:
        raise ValueError('Window length not divisible by legacy stride; use independent audit design')
    deoverlap = window_rows // int(step[0])
    for offset in range(deoverlap):
        sub = measures.iloc[offset::deoverlap]
        base = sub[sub['epoch'].str.contains('baseline')]
        high = sub[sub['epoch'].str.contains('plateau')]
        if len(base) and len(high):
            overlap_offsets.append({'offset': offset, 'baseline_windows': len(base),
                                    'plateau_windows': len(high),
                                    'TC_mean_difference_nats': float(base.TC.mean() - high.TC.mean()),
                                    'O_mean_difference_nats': float(base.O.mean() - high.O.mean())})

    out = {
        'source_metrics': 'original package derived tables; no estimator re-fitting',
        'legacy_observation_rows': int(len(ticks)),
        'legacy_runtime_tick_unique': int(ticks['t'].nunique()),
        'legacy_runtime_tick_repeated_values': int((ticks['t'].value_counts() > 1).sum()),
        'legacy_observation_row_index_unique': int(ticks['tick_idx'].nunique()),
        'legacy_nonbinary_has_text_values': int((~ticks['has_text'].isin([0, 1])).sum()),
        'tc_dtc_o_window_count': int(len(measures)),
        'mip_window_count': int(len(partitions)),
        'window_rows_stated_in_readme': window_rows,
        'window_stride_observed': int(step[0]),
        'adjacent_window_overlap_fraction': 1 - float(step[0]) / window_rows,
        'TC_DTC_O_identity_max_abs_residual': float(np.max(np.abs(measures.TC - measures.DTC - measures.O))),
        'epoch_metrics': epoch,
        'MIP_singleton_counts': singletons.to_dict(orient='records'),
        'baseline_O_negative': int((measures.loc[base_mask, 'O'] < 0).sum()),
        'baseline_windows': int(base_mask.sum()),
        'plateau_O_negative': int((measures.loc[plateau_mask, 'O'] < 0).sum()),
        'plateau_windows': int(plateau_mask.sum()),
        'nonoverlapping_offset_comparisons': overlap_offsets,
        'direction_TC_positive_offsets': int(sum(x['TC_mean_difference_nats'] > 0 for x in overlap_offsets)),
        'direction_O_positive_offsets': int(sum(x['O_mean_difference_nats'] > 0 for x in overlap_offsets)),
    }
    return out


def stage_reproduction(z: zipfile.ZipFile, prefix: str, dest: Path) -> None:
    upstream = dest / 'upstream_packages'
    upstream.mkdir(parents=True, exist_ok=True)
    scripts = dest / 'scripts'
    scripts.mkdir(parents=True, exist_ok=True)
    (scripts / 'reproduce_paper_artifacts.py').write_bytes(
        archive_member(z, prefix, 'scripts/reproduce_paper_artifacts.py'))

    with zipfile.ZipFile(upstream / 'tables.zip', 'w', compression=zipfile.ZIP_DEFLATED) as tab:
        for name in z.namelist():
            if name.startswith(prefix + 'tables/') and not name.endswith('/'):
                tab.writestr(name[len(prefix):], z.read(name))

    with zipfile.ZipFile(io.BytesIO(archive_member(z, prefix, 'consciousness_package.zip'))) as original:
        root = 'consciousness_package/'
        with zipfile.ZipFile(upstream / 'consciousness_package.zip', 'w',
                             compression=zipfile.ZIP_DEFLATED) as cons:
            for n in original.namelist():
                if n.startswith(root) and n != root and not n.endswith('/'):
                    cons.writestr(n[len(root):], original.read(n))
        with zipfile.ZipFile(upstream / 'regenerated_missing_figures.zip', 'w',
                             compression=zipfile.ZIP_STORED) as supplementary:
            for name in ('consciousness_metrics_dashboard_heatmap.png',
                         'consciousness_metrics_dashboard_heatmap_v2.png'):
                supplementary.writestr(name, original.read(root + 'figures/' + name))


def reproduction_check(z: zipfile.ZipFile, prefix: str, dest: Path) -> dict:
    stage_reproduction(z, prefix, dest)
    cmd = [sys.executable, str(dest/'scripts/reproduce_paper_artifacts.py'),
           '--upstream-dir', str(dest/'upstream_packages'),
           '--out-dir', str(dest/'regenerated'),
           '--paper-fig-dir', str(dest/'regenerated_paper_figures'),
           '--manifest-path', str(dest/'regenerated_manifest.json')]
    proc = subprocess.run(cmd, cwd=dest, capture_output=True, text=True, timeout=120)
    result = {'status': 'PASS' if proc.returncode == 0 else 'FAIL',
              'returncode': proc.returncode, 'stdout': proc.stdout[-2000:],
              'stderr_tail': proc.stderr[-2000:]}
    if proc.returncode:
        return result

    table_results = []
    for name in z.namelist():
        if name.startswith(prefix + 'tables/table_') and name.endswith('.csv'):
            short = Path(name).name
            archived = pd.read_csv(io.BytesIO(z.read(name)))
            regenerated = pd.read_csv(dest/'regenerated'/'tables'/short)
            structure = list(archived.columns) == list(regenerated.columns) and len(archived) == len(regenerated)
            matching = structure
            max_abs = None
            if structure:
                numerics = archived.select_dtypes(include='number').columns
                for col in archived.columns:
                    if col in numerics:
                        a = archived[col].to_numpy(dtype=float)
                        b = regenerated[col].to_numpy(dtype=float)
                        differences = np.abs(a-b)
                        if differences.size and np.isfinite(differences).any():
                            m = float(np.nanmax(differences))
                            max_abs = m if max_abs is None else max(max_abs, m)
                        matching = matching and bool(np.allclose(a, b, rtol=1e-12, atol=1e-12, equal_nan=True))
                    else:
                        matching = matching and bool(archived[col].fillna('').equals(regenerated[col].fillna('')))
            table_results.append({'name': short, 'numerically_matching': bool(matching),
                                  'max_abs_difference': max_abs})
    figures = []
    for name in z.namelist():
        if name.startswith(prefix+'paper_figures/') and name.endswith('.png'):
            short = Path(name).name
            f = dest/'regenerated'/'figures'/short
            figures.append({'name': short, 'generated': f.is_file(),
                            'sha256_exact_match': bool(f.is_file() and digest(f.read_bytes()) == digest(z.read(name)))})
    result['derived_tables'] = table_results
    result['all_derived_tables_numerically_matching'] = all(x['numerically_matching'] for x in table_results)
    result['regenerated_figures'] = figures
    return result


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive', type=Path, required=True)
    ap.add_argument('--out-dir', type=Path, required=True)
    ap.add_argument('--reproduce', action='store_true', help='execute the original archived figure/table reproducer')
    args = ap.parse_args()
    archive = args.archive.resolve()
    dest = args.out_dir.resolve()
    if dest == archive.parent or archive == dest or archive.is_relative_to(dest):
        raise SystemExit('Choose a separate output directory to preserve the original archive.')
    dest.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(archive) as z:
        prefix_candidates = [n[:-len('README.md')] for n in z.namelist() if n.endswith('/README.md')]
        if len(prefix_candidates) != 1:
            raise ValueError('Ambiguous package root; expected one top-level README.md')
        prefix = prefix_candidates[0]
        result = {
            'source_archive_filename': archive.name,
            'source_archive_sha256': digest(archive.read_bytes()),
            'manifest_verification': validate_manifest(z, prefix),
            'measurements': audit_metrics(z, prefix),
        }
        if args.reproduce:
            result['reproduction'] = reproduction_check(z, prefix, dest)
    (dest/'mirum_isb_audit.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({'archive_sha256': result['source_archive_sha256'],
                      'manifest_matching': result['manifest_verification']['matching_count'],
                      'manifest_listed': result['manifest_verification']['listed_count'],
                      'O_identity_residual': result['measurements']['TC_DTC_O_identity_max_abs_residual'],
                      'legacy_row_count': result['measurements']['legacy_observation_rows'],
                      'nonoverlap_TC_direction': result['measurements']['direction_TC_positive_offsets'],
                      'nonoverlap_O_direction': result['measurements']['direction_O_positive_offsets'],
                      'reproduction_status': result.get('reproduction', {}).get('status'),
                      'all_derived_tables_numerically_matching': result.get('reproduction', {}).get('all_derived_tables_numerically_matching')}, indent=2))
    return 0 if result.get('reproduction', {}).get('status') != 'FAIL' else 1


if __name__ == '__main__':
    raise SystemExit(main())
