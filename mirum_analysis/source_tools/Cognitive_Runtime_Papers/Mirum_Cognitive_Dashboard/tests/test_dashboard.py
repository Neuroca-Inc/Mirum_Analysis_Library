from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

import numpy as np
import pandas as pd
import pytest

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from dashboard_engine import (historical_tables,build_dataset,permutation_entropy,
                              lz_norm,read_external,window_metrics,file_sha256)
from run_dashboard import write_dashboard

@pytest.fixture(scope='module')
def source():
    return historical_tables(ROOT/'inputs/legacy_observations.zip')

@pytest.fixture(scope='module')
def historical(source):
    return build_dataset(source['trace'],{'source_name':'Historical measured trace','sha256':'parent archive'},label='Research trace',historical=source)


def test_historical_observations_and_provenance(source,historical):
    raw=source['trace']
    assert len(raw)==15040
    assert historical['meta']['tick_start']==0
    assert historical['meta']['tick_end']==15039
    assert len(historical['windows'])==228
    assert historical['meta']['n_windows']==228
    assert len(set(raw['tick_idx']))==len(raw)
    assert raw['t'].duplicated().sum()==31
    assert historical['meta']['historical'] is True


def test_bandt_pompe_matches_archived_window(source,historical):
    actual=permutation_entropy(source['trace']['firing_var'].iloc[:512].to_numpy())
    assert actual==pytest.approx(0.9012977327200719,abs=1e-14)
    assert historical['windows'][0]['perm_entropy_norm']==pytest.approx(actual,abs=1e-14)


def test_archived_granger_recovered(historical):
    density={x['regime']:x for x in historical['granger_density']}
    assert density['0']['significant']==1
    assert density['0']['tested']==12
    assert density['0']['density']==pytest.approx(1/12)
    assert density['4']['significant']==9
    assert density['4']['tested']==12
    assert density['4']['density']==pytest.approx(.75)


def test_epci_samples_and_disclosure(historical):
    e=historical['epci']
    assert e['available']
    assert e['n_events']==20
    assert e['n_baseline']==200
    assert e['event_mean']==pytest.approx(.04704094218306323,abs=1e-12)
    assert e['paper_reference_summary']['baseline_mean_random200']==pytest.approx(.04544275632684377,abs=1e-12)
    assert abs(e['baseline_mean']-e['paper_reference_summary']['baseline_mean_random200'])>1e-5


def test_historical_reference_dials(historical):
    assert len(historical['psd'])==5
    assert len(historical['dfa'])==6
    assert len(historical['mpe'])==30
    assert historical['corr_dim']['D2']==pytest.approx(1.8883976402951248)
    assert historical['state']['available']
    assert historical['state']['n_observations']==15040
    assert len(historical['state']['pc1'])>=1000
    assert len(historical['resource_segments'])==4


def test_external_import_preserves_source_and_uses_endo_tick(tmp_path,source):
    df=source['trace'].iloc[:1200].copy()
    df=df.rename(columns={'tick_idx':'update_counter','firing_var':'raw_variance'})
    p=tmp_path/'recording.csv'
    df.to_csv(p,index=False)
    h=file_sha256(p)
    mapping={'endo_tick':'update_counter','firing_var':'raw_variance'}
    observed,info=read_external(p,max_rows=1500)
    run=build_dataset(observed,info,label='Observed external slice',mapping=mapping,max_baselines=10)
    assert run['meta']['n_ticks']==1200
    assert len(run['windows'])==11
    assert all('endo_tick' in run['signals'] for _ in [0])
    assert run['meta']['historical'] is False
    assert len(run['granger_links'])==24
    assert file_sha256(p)==h
    assert sorted(p.parent.iterdir())==[p]


def test_missing_field_is_not_replaced_with_fabricated_measurement(tmp_path,source):
    df=source['trace'].iloc[:600].copy().drop(columns=['vt_unique'])
    p=tmp_path/'incomplete.csv'
    df.to_csv(p,index=False)
    observed,info=read_external(p)
    run=build_dataset(observed,info,label='Incomplete',max_baselines=0)
    assert 'vt_unique' in run['meta']['missing_paper_channels']
    assert run['granger_links']==[]
    assert 'vt_unique' not in run['windows'][0]


def test_jsonl_nested_telemetry_import(tmp_path,source):
    p=tmp_path/'sample.jsonl'
    df=source['trace'].iloc[:600]
    with p.open('w',encoding='utf-8') as f:
        for row in df.to_dict('records'):
            s={'endo_tick':row['tick_idx'],'telemetry':{'connectome_entropy':row['connectome_entropy'],'firing_var':row['firing_var']}}
            f.write(json.dumps(s)+'\n')
    data,meta=read_external(p,max_rows=600)
    run=build_dataset(data,meta,label='JSONL new',max_baselines=0)
    assert run['meta']['n_ticks']==600
    assert len(run['windows'])==2
    assert 'complexity_cycles' in run['meta']['missing_paper_channels']


def test_standalone_html_has_all_resources(tmp_path,historical):
    p=tmp_path/'mirum.html'
    digest=write_dashboard(p,[historical])
    content=p.read_text()
    assert hashlib.sha256(p.read_bytes()).hexdigest()==digest
    assert 'plotly.js v' in content
    assert '__RUNS_JSON__' not in content
    assert '__PLOTLY_JS__' not in content
    assert '<script type="application/json" id="bundled-runs">' in content
    assert 'fig1_dashboard_heatmap_windows' in content
    assert 'research archive' in content.lower()
    assert p.stat().st_size>5_000_000
