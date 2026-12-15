#!/usr/bin/env python3
"""Read-only, reproducible analysis of the archived predictive-feature paper.

This script never imports code from the reviewed package, opens no current VDM
runtime, and does not mutate organism state. It requires numpy, pandas and
scikit-learn and writes only the selected output directory.
"""
import argparse
import hashlib
import io
import json
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler


def read_package(zf, suffix):
    members = [name for name in zf.namelist() if name.endswith(suffix)]
    if len(members) != 1:
        raise ValueError(f"Expected one package member matching {suffix}, found {len(members)}")
    return zf.read(members[0])


def fit_and_score(x_train, y_train, x_test, y_test):
    model = make_pipeline(
        StandardScaler(),
        LogisticRegression(max_iter=2000, class_weight="balanced", solver="liblinear"),
    )
    model.fit(x_train, y_train)
    prob = model.predict_proba(x_test)[:, 1]
    return float(roc_auc_score(y_test, prob)), float(average_precision_score(y_test, prob))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", required=True, help="Original Predictive_Feature_Architectures_Lietz ZIP")
    parser.add_argument("--out", required=True, help="Separate read-only analysis output folder")
    args = parser.parse_args()
    archive = Path(args.archive)
    output = Path(args.out)
    output.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(archive) as zf:
        manifest = json.loads(read_package(zf, "/PROVENANCE_manifest.json"))
        errors = []
        for row in manifest['files']:
            payload = read_package(zf, '/' + row['path'])
            if len(payload) != row['size'] or hashlib.sha256(payload).hexdigest() != row['sha256']:
                errors.append(row['path'])
        if errors:
            raise AssertionError(f"Manifest mismatch: {errors}")
        table_bytes = read_package(zf, "/tables/tick_table_1k.csv.gz")
        df = pd.read_csv(io.BytesIO(table_bytes), compression="gzip")
        recorded = pd.read_csv(io.BytesIO(read_package(zf, "/tables/motor_gate_model_performance.csv")))

    # The manuscript's feature list, not a newly selected or runtime-installed feature set.
    features = recorded.iloc[0]['features'].split(',')
    assert 'b1_z' in features and 'recent_input_any_W50' in features
    assert np.array_equal(df['t'].to_numpy(), np.arange(df.t.iat[0], df.t.iat[-1] + 1)), "Tick discontinuity"
    assert set(df['did_say'].unique()) == {0, 1}, "Invalid label"
    # Match the original script: past 50 steps, excluding the current update tick.
    df['recent_input_any_W50'] = df['has_input'].rolling(50, min_periods=1).max().shift(1).fillna(0).astype(int)
    X = df[features].astype(float).to_numpy()
    y = df['did_say'].astype(int).to_numpy()
    assert np.isfinite(X).all(), 'Feature NaN or Inf'
    b1_index = features.index('b1_z')
    all_ids = list(range(len(features)))
    no_b1_ids = [k for k in all_ids if k != b1_index]
    baseline_split = int(len(y) * 0.7)
    metrics=[]
    for horizon in [0, 1, 2, 3, 5, 10, 20, 50]:
        x_at = X[:-horizon] if horizon else X
        target = y[horizon:] if horizon else y
        cut = baseline_split - horizon
        for kind, columns in [('all_features',all_ids),('without_b1_z',no_b1_ids),('b1_z_only',[b1_index])]:
            auc, ap_score = fit_and_score(x_at[:cut,columns], target[:cut],
                                          x_at[cut:,columns], target[cut:])
            metrics.append({'lead_endo_ticks':horizon,'model':kind,
                            'test_rows':int(len(target[cut:])),
                            'test_say_events':int(target[cut:].sum()),
                            'test_prevalence':float(target[cut:].mean()),
                            'roc_auc':auc,'avg_precision':ap_score})
        raw = x_at[cut:,b1_index]
        metrics.append({'lead_endo_ticks':horizon,'model':'raw_b1_z',
                        'test_rows':int(len(target[cut:])),
                        'test_say_events':int(target[cut:].sum()),
                        'test_prevalence':float(target[cut:].mean()),
                        'roc_auc':float(roc_auc_score(target[cut:],raw)),
                        'avg_precision':float(average_precision_score(target[cut:],raw))})
    lagged = pd.DataFrame(metrics)
    lagged.to_csv(output/'prospective_gate_lag_ablation.csv', index=False)

    rng = np.random.default_rng(20261008)
    shuffled_train = rng.permutation(y[:baseline_split])
    shuffled_test = rng.permutation(y[baseline_split:])
    shuffle_auc, shuffle_ap = fit_and_score(X[:baseline_split], shuffled_train,
                                            X[baseline_split:], shuffled_test)

    group = df.groupby(['b1_spike','has_input'])['did_say'].agg(['size','sum','mean']).reset_index()
    group.to_csv(output/'spike_input_event_table.csv', index=False)
    trans = df['transition'].astype(bool)
    transition_stats = {
        'macro_transitions':int(trans.sum()),
        'say_events_at_transition':int(df.loc[trans,'did_say'].sum()),
        'boundary_spikes_at_transition':int(df.loc[trans,'b1_spike'].sum()),
        'say_rate_at_transition':float(df.loc[trans,'did_say'].mean()),
        'say_rate_global':float(df.did_say.mean()),
        'say_rate_enrichment':float(df.loc[trans,'did_say'].mean()/df.did_say.mean()),
        'b1_spike_rate_at_transition':float(df.loc[trans,'b1_spike'].mean()),
        'b1_spike_rate_global':float(df.b1_spike.mean()),
        'b1_spike_enrichment':float(df.loc[trans,'b1_spike'].mean()/df.b1_spike.mean()),
    }
    profile=[]
    event_ids = np.flatnonzero(y)
    for offset in range(-10, 11):
        valid = event_ids[(event_ids+offset>=0)&(event_ids+offset<len(y))] + offset
        profile.append({'offset_endo_ticks_from_say':offset, 'event_count':int(len(valid)),
                        'b1_z_mean':float(df.b1_z.to_numpy()[valid].mean()),
                        'active_edges_mean':float(df.active_edges.to_numpy()[valid].mean()),
                        'vt_coverage_mean':float(df.vt_coverage.to_numpy()[valid].mean())})
    pd.DataFrame(profile).to_csv(output/'say_event_aligned_profile.csv', index=False)

    historic = lagged[(lagged.lead_endo_ticks==0)&(lagged.model=='all_features')].iloc[0]
    historic_auc = float(recorded.iloc[0]['auc_test'])
    historic_ap = float(recorded.iloc[0]['avg_precision_test'])
    reproduction = {
        'auc_abs_error':float(abs(historic.roc_auc-historic_auc)),
        'ap_abs_error':float(abs(historic.avg_precision-historic_ap)),
        'auc_pass':bool(abs(historic.roc_auc-historic_auc)<5e-5),
        'ap_pass':bool(abs(historic.avg_precision-historic_ap)<1e-4),
    }
    report = {
        'analysis_type':'read-only historical package reanalysis',
        'archive_sha256':hashlib.sha256(archive.read_bytes()).hexdigest(),
        'table_sha256':hashlib.sha256(table_bytes).hexdigest(),
        'manifest_entries_verified':len(manifest['files']),
        'manifest_status':'PASS',
        'rows':int(len(df)),
        'endo_tick_start':int(df.t.min()), 'endo_tick_end':int(df.t.max()),
        'say_events':int(y.sum()), 'boundary_spikes':int(df.b1_spike.sum()),
        'source_feature_order':features,
        'shuffle_control':{'auc':shuffle_auc,'ap':shuffle_ap},
        'historical_reproduction':reproduction,
        'macrostate_transition':transition_stats,
        'interpretation':'lead=0 scores recognition of a release on the same update tick; lead>0 scores advance prediction. No native action selection, external feedback contingency, or retained motor learning is assessed.',
        'original_source':'Predictive_Feature_Architectures_Lietz/tables/tick_table_1k.csv.gz'
    }
    (output/'checks.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')

    print('MANIFEST:', report['manifest_status'], len(manifest['files']), 'files verified')
    print('DATA: PASS', len(df), 'contiguous update ticks,', y.sum(), 'say events')
    print('ORIGINAL_AUC: ', 'PASS' if reproduction['auc_pass'] else 'FAIL', 'error=',reproduction['auc_abs_error'])
    print('ORIGINAL_AP:  ', 'PASS' if reproduction['ap_pass'] else 'FAIL', 'error=',reproduction['ap_abs_error'])
    print('SHUFFLED_LABEL_CONTROL: AUC=',round(shuffle_auc,6),'AP=',round(shuffle_ap,6))
    print('MACROSTATE_ENRICHMENT: say=',round(transition_stats['say_rate_enrichment'],3),
          'B1=',round(transition_stats['b1_spike_enrichment'],3))
    print('AVERAGE_PRECISION:')
    print(lagged.pivot(index='lead_endo_ticks',columns='model',values='avg_precision').round(5).to_string())
    print('ROC_AUC:')
    print(lagged.pivot(index='lead_endo_ticks',columns='model',values='roc_auc').round(5).to_string())
    print('RESULTS:',output)

if __name__ == '__main__':
    main()
