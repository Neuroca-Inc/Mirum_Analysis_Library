#!/usr/bin/env python3
"""Read-only, offline metastable-structure observer for Mirum experiment artifacts.

This analyzer NEVER modifies organism state, Engrams, Germs or runtime configuration.
It operates on exported structural snapshots and an optional endogenous-tick
observation stream. Cluster membership is RETROSPECTIVE and must not be used as
an unearned endogenous controller or an assumed cognitive-state identity.

Example (archived 1k-run instrumentation):
  python mirum_regime_observer.py --snapshots fixtures/snapshot_metrics_fullrun.csv \
    --observations fixtures/input_flags_fullrun.csv.gz --input-column has_input \
    --expected-input-sparse 1 --expected-input-dense 0 \
    --reported-transitions fixtures/phase_transition_events_fullrun.csv \
    --output results

New sensorimotor experiments should preregister their control-channel mapping
and expected direction before running. No default association is assumed.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Optional

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as src:
        for part in iter(lambda: src.read(1 << 20), b''):
            digest.update(part)
    return digest.hexdigest()


def _find_column(frame: pd.DataFrame, names: tuple[str, ...], explicit: Optional[str] = None) -> str:
    if explicit:
        if explicit not in frame:
            raise ValueError(f'Required column {explicit!r} not found; columns={list(frame)}')
        return explicit
    hits = [name for name in names if name in frame]
    if not hits:
        raise ValueError(f'None of {names} found in {list(frame)}')
    return hits[0]


def read_snapshots(path: Path, tick_column: Optional[str], edges_column: Optional[str],
                   gini_column: Optional[str], nodes_column: Optional[str]) -> pd.DataFrame:
    frame = pd.read_csv(path)
    tc = _find_column(frame, ('endo_tick','tick','t'), tick_column)
    ec = _find_column(frame, ('nnz','nnz_edges','active_edges'), edges_column)
    gc = _find_column(frame, ('gini_out','deg_gini_out','gini_out_degree'), gini_column)
    nc = _find_column(frame, ('N','node_count','neuron_count'), nodes_column)
    out = pd.DataFrame({
        'endo_tick': pd.to_numeric(frame[tc], errors='raise').astype('int64'),
        'nnz': pd.to_numeric(frame[ec], errors='raise').astype('int64'),
        'gini_out': pd.to_numeric(frame[gc], errors='raise').astype('float64'),
        'neuron_count': pd.to_numeric(frame[nc], errors='raise').astype('int64'),
    })
    if any(out['neuron_count'] <= 0) or any(out['nnz'] < 0):
        raise ValueError('Invalid neuron count or negative edge count')
    if not np.isfinite(out['gini_out']).all() or ((out['gini_out'] < 0) | (out['gini_out'] > 1)).any():
        raise ValueError('Invalid Gini values; expected finite values in [0,1]')
    if (out['nnz'] > out['neuron_count'] ** 2).any():
        raise ValueError('More edges than a simple directed graph can contain')
    if out['endo_tick'].duplicated().any():
        raise ValueError('Duplicate endogenous snapshot ticks')
    out = out.sort_values('endo_tick').reset_index(drop=True)
    out['edges_per_neuron'] = out['nnz'] / out['neuron_count']
    ordered_frame=frame.assign(_endo_tick_internal=pd.to_numeric(frame[tc],errors='raise').astype('int64'))
    ordered_frame=ordered_frame.sort_values('_endo_tick_internal').reset_index(drop=True)
    for source,target in [('hellinger_adc_mass_prev','adc_hellinger_from_previous'),
                          ('hellinger_outdeg_prev','degree_hellinger_from_previous'),
                          ('hellinger_W_prev','field_hellinger_from_previous')]:
        if source in ordered_frame:
            out[target] = pd.to_numeric(ordered_frame[source],errors='coerce').to_numpy()
    return out


def classify_two_basins(snapshots: pd.DataFrame, seed: int,
                        expected_gini_convention: Optional[str] = None) -> tuple[pd.DataFrame,dict]:
    if len(snapshots) < 3:
        raise ValueError('At least 3 snapshots required for two-cluster classification')
    values = snapshots[['nnz','gini_out']].to_numpy(dtype=float)
    if (values.std(axis=0) == 0).any():
        raise ValueError('Two-order-parameter basin analysis requires nonzero variance in both parameters')
    scaler = StandardScaler().fit(values)
    scaled = scaler.transform(values)
    km = KMeans(n_clusters=2, random_state=seed, n_init=10)
    labels = km.fit_predict(scaled)
    centers = scaler.inverse_transform(km.cluster_centers_)
    dense_cluster = int(np.argmax(centers[:,0]))
    name_of = {dense_cluster: 'dense', 1-dense_cluster: 'sparse'}
    out=snapshots.copy()
    out['structural_regime'] = pd.Series(labels).map(name_of).to_numpy()
    out['basin_transition'] = out['structural_regime'].ne(out['structural_regime'].shift())
    out.loc[0,'basin_transition'] = False
    out['regime_dwell_id'] = out['basin_transition'].cumsum().astype(int)
    out['order_parameter_displacement_z'] = np.r_[np.nan, np.linalg.norm(np.diff(scaled,axis=0),axis=1)]
    clusters=[]
    for i in range(2):
        subset=out[labels==i]
        clusters.append({'regime':name_of[i], 'snapshots':len(subset),
                         'nnz_center':float(centers[i,0]),
                         'gini_center':float(centers[i,1]),
                         'edges_per_neuron_mean':float(subset.edges_per_neuron.mean())})
    center_distance = float(np.linalg.norm(km.cluster_centers_[0]-km.cluster_centers_[1]))
    return out, {'metric_convention': expected_gini_convention or 'gini_column_supplied_by_source',
                 'center_distance_standardized':center_distance, 'clusters':clusters}


def hub_recurrence_and_fisher(snapshots_path: Path, far_gap_snapshots: int,
                              hub_threshold: float) -> dict:
    """Offline-only archived hub recurrence; no global runtime scan or mutation."""
    original=pd.read_csv(snapshots_path)
    result={}
    if 'top20_hubs' in original:
        def as_hubset(item):
            value=str(item).strip()
            if value.startswith('['):
                return set(int(v) for v in json.loads(value))
            return set(int(v) for v in value.split(';') if v.strip())
        tc=_find_column(original,('endo_tick','tick','t'))
        original=original.sort_values(tc)
        hubs=[as_hubset(x) for x in original['top20_hubs']]
        def jacc(a,b):
            denom=len(a|b)
            return len(a&b)/denom if denom else 0.0
        adjacent=[jacc(hubs[i-1],hubs[i]) for i in range(1,len(hubs))]
        pairs=[]
        if far_gap_snapshots>=0:
            for i in range(len(hubs)):
                for j in range(i+far_gap_snapshots+1,len(hubs)):
                    value=jacc(hubs[i],hubs[j])
                    if value>=hub_threshold:
                        pairs.append((int(original[tc].iloc[i]),int(original[tc].iloc[j]),float(value)))
        result['hubs']={'mean_adjacent_jaccard':float(np.mean(adjacent)),
                        'far_recurrences':len(pairs),
                        'largest_recurrence_separation_endo_ticks':max((b-a for a,b,_ in pairs),default=None),
                        'min_separation_snapshots':far_gap_snapshots,
                        'similarity_threshold':hub_threshold}
    if 'hellinger_adc_mass_prev' in original:
        values=pd.to_numeric(original['hellinger_adc_mass_prev'],errors='coerce').dropna().to_numpy()
        q=int(np.floor(0.2*len(values)))
        if q>=1:
            first=float(np.median(values[:q]));last=float(np.median(values[-q:]))
            result['adc_territory_distribution']={
              'first_20pct_median_hellinger':first,'last_20pct_median_hellinger':last,
              'early_over_late_ratio':first/last if last>0 else None,
              'note':'Hellinger-distance relaxation is structural, not proof of learned capability'}
    return result


def read_observations(path: Path, input_column: str, tick_column: Optional[str]) -> pd.DataFrame:
    frame=pd.read_csv(path)
    tc = _find_column(frame, ('endo_tick','tick','t'), tick_column)
    if input_column not in frame:
        raise ValueError(f'Input/control channel {input_column!r} not present')
    out=pd.DataFrame({'endo_tick':pd.to_numeric(frame[tc],errors='raise').astype('int64'),
                      'control_state':pd.to_numeric(frame[input_column], errors='coerce')})
    if out.endo_tick.duplicated().any():
        raise ValueError('Duplicate ticks in observation stream')
    out=out.sort_values('endo_tick').reset_index(drop=True)
    vals=set(out.control_state.dropna().unique())
    if not vals.issubset({0.0,1.0}):
        raise ValueError('The selected control channel must be binary 0/1')
    return out


def exact_circular_shift_null(observations: pd.DataFrame, ticks: np.ndarray,
                              expectations: np.ndarray) -> dict:
    """All rotations of a regular tick sequence; preserves its autocorrelation.

    A rotated input/control record is an *association* null, not a randomized
    causal intervention or a proof of endogenous action-specific learning.
    """
    base=observations['control_state'].to_numpy(dtype=float)
    observed_ticks=observations['endo_tick'].to_numpy(dtype=np.int64)
    if np.any(np.diff(observed_ticks)!=1):
        raise ValueError('Exact circular-shift null requires gap-free, consecutive endo_tick observations')
    if not np.isfinite(base).all():
        raise ValueError('Exact circular-shift null requires nonmissing control values')
    index=ticks.astype(np.int64)-observed_ticks[0]
    if np.any(index<0) or np.any(index>=len(base)):
        raise ValueError('Transition ticks fall outside the observation stream')
    observed = int(np.sum(base[index]==expectations))
    # Iterate shifts without materializing a potentially huge O(T^2) matrix.
    exceed=0
    hist=np.zeros(len(ticks)+1,dtype=np.int64)
    for shift in range(1,len(base)):
        score=int(np.sum(base[(index+shift)%len(base)]==expectations))
        hist[score]+=1
        exceed+=score>=observed
    return {'matches':observed,'possible_matches':len(ticks),
            'control_present_fraction':float(np.mean(base)),
            'null_nonzero_circular_shifts':len(base)-1,
            'null_greater_or_equal':int(exceed),
            'p_one_sided_exact_with_identity_correction':float((exceed+1)/len(base)),
            'score_histogram':{str(i):int(v) for i,v in enumerate(hist) if v>0}}


def transition_event_windows(snapshots: pd.DataFrame, observations: Optional[pd.DataFrame],
                             window_ticks: int,
                             sparse_expectation: Optional[int], dense_expectation: Optional[int]) -> tuple[pd.DataFrame,Optional[dict]]:
    rows=snapshots[snapshots['basin_transition']].copy()
    rows['previous_regime'] = snapshots['structural_regime'].shift()[rows.index].values
    rows['direction'] = rows['previous_regime'] + '->' + rows['structural_regime']
    control_null = None
    if observations is not None:
        idx=observations.set_index('endo_tick')['control_state']
        vals = observations.set_index('endo_tick')
        rows['control_at_transition'] = idx.reindex(rows['endo_tick']).to_numpy()
        pre=[]; post=[]
        ticks=np.asarray(observations['endo_tick'], dtype=np.int64)
        values=np.asarray(observations['control_state'], dtype=float)
        # Fast interval queries on sorted observation ticks, no full-size event-time join.
        finite=np.isfinite(values).astype(np.int64)
        csum=np.r_[0,np.cumsum(np.where(np.isfinite(values),values,0.0))]
        nsum=np.r_[0,np.cumsum(finite)]
        def interval(lo:int,hi:int)->float:
            a=np.searchsorted(ticks,lo,'left'); b=np.searchsorted(ticks,hi,'right')
            return float((csum[b]-csum[a])/(nsum[b]-nsum[a])) if nsum[b]>nsum[a] else float('nan')
        for tick in rows.endo_tick:
            pre.append(interval(int(tick)-window_ticks,int(tick)-1))
            post.append(interval(int(tick)+1,int(tick)+window_ticks))
        rows['control_pre_window_fraction'] = pre
        rows['control_post_window_fraction'] = post
        if (sparse_expectation is None) != (dense_expectation is None):
            raise ValueError('Provide both expected control values, or neither')
        if sparse_expectation is not None:
            expects=np.where(rows['structural_regime']=='sparse',sparse_expectation,dense_expectation)
            rows['expected_control_state'] = expects
            rows['control_match'] = rows['control_at_transition'].to_numpy()==expects
            control_null=exact_circular_shift_null(observations, rows['endo_tick'].to_numpy(), np.asarray(expects))
    return rows,control_null


def run(args: argparse.Namespace) -> dict:
    s=Path(args.snapshots);o=Path(args.output);o.mkdir(parents=True,exist_ok=True)
    if args.window_ticks < 1:
        raise ValueError('window-ticks must be positive')
    snaps=read_snapshots(s,args.snapshot_tick_column,args.edges_column,args.gini_column,args.nodes_column)
    segmented, centers=classify_two_basins(snaps,args.seed,args.gini_convention)
    obs=None
    if args.observations:
        obs=read_observations(Path(args.observations),args.input_column,args.observations_tick_column)
    trans,null=transition_event_windows(segmented,obs,args.window_ticks,
                                        args.expected_input_sparse,args.expected_input_dense)
    additional_metrics=hub_recurrence_and_fisher(s,args.far_gap_snapshots,args.hub_similarity_threshold)
    if args.reported_transitions:
        published=pd.read_csv(args.reported_transitions)
        col=_find_column(published,('endo_tick','tick','t'))
        same=sorted(published[col].astype(int).tolist())==sorted(trans.endo_tick.astype(int).tolist())
        if not same:
            raise ValueError('Computed transition ticks disagree with supplied reported transition reference')
    segmented.to_csv(o/'regime_snapshots.csv',index=False)
    trans.to_csv(o/'regime_transitions.csv',index=False)
    dwell=segmented.groupby('regime_dwell_id',as_index=False).agg(
        regime=('structural_regime','first'),start_endo_tick=('endo_tick','min'),
        last_snapshot_endo_tick=('endo_tick','max'),n_snapshots=('endo_tick','size'))
    cadence=float(np.median(np.diff(segmented.endo_tick)))
    dwell['observed_cadence_weighted_duration_endo_ticks']=dwell['n_snapshots']*cadence
    dwell['first_to_last_span_plus_cadence_endo_ticks']=dwell['last_snapshot_endo_tick']-dwell['start_endo_tick']+cadence
    dwell['unobserved_gap_endo_ticks']=dwell['first_to_last_span_plus_cadence_endo_ticks']-dwell['observed_cadence_weighted_duration_endo_ticks']
    dwell.to_csv(o/'regime_dwells.csv',index=False)
    out={
      'status':'PASS', 'meaning':'Offline retrospective instrumentation, not proof of learning or awareness',
      'coordinates':{'endo_tick':'discrete endogenous update index',
                     'exo_time_s':'not used as causal variable'},
      'sources':{'snapshots':{'path':str(s),'sha256':sha256(s)},
                 **({'observations':{'path':args.observations,'sha256':sha256(Path(args.observations))}} if args.observations else {})},
      'method':{'order_parameters':['nnz','gini_out'], 'classification':'standardized two-cluster KMeans',
                'seed':args.seed,'observation_window_endo_ticks':args.window_ticks,
                'input_column':args.input_column if obs is not None else None,
                'input_control_expectation':{'sparse':args.expected_input_sparse,'dense':args.expected_input_dense} if args.expected_input_sparse is not None else None,
                'causal_claim':'none'},
      'basins':centers,'structural_recurrence_and_relaxation':additional_metrics,
      'snapshot_intervals_missing':int(np.sum(np.diff(segmented.endo_tick) > float(np.median(np.diff(segmented.endo_tick))))),
      'n_snapshots':len(segmented),'n_transitions':len(trans),
      'transition_endo_ticks':trans.endo_tick.astype(int).tolist(),
      'input_alignment_null':null,
      'outputs':['regime_snapshots.csv','regime_transitions.csv','regime_dwells.csv','regime_summary.json']
    }
    (o/'regime_summary.json').write_text(json.dumps(out,indent=2)+'\n',encoding='utf-8')
    return out


def parse_args():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--snapshots',required=True)
    parser.add_argument('--observations',default=None,help='Optional per-endo-tick CSV or CSV.GZ with a binary control channel')
    parser.add_argument('--output',required=True)
    parser.add_argument('--snapshot-tick-column')
    parser.add_argument('--observations-tick-column')
    parser.add_argument('--edges-column')
    parser.add_argument('--gini-column')
    parser.add_argument('--nodes-column')
    parser.add_argument('--gini-convention',default='source_gini_out; verify raw definition before cross-run comparison')
    parser.add_argument('--input-column',default='has_input')
    parser.add_argument('--expected-input-sparse',type=int,choices=(0,1))
    parser.add_argument('--expected-input-dense',type=int,choices=(0,1))
    parser.add_argument('--reported-transitions')
    parser.add_argument('--window-ticks',type=int,default=120)
    parser.add_argument('--far-gap-snapshots',type=int,default=50)
    parser.add_argument('--hub-similarity-threshold',type=float,default=0.6)
    parser.add_argument('--seed',type=int,default=0)
    return parser.parse_args()


if __name__=='__main__':
    summary=run(parse_args())
    print(json.dumps({'status':summary['status'],'n_snapshots':summary['n_snapshots'],
                      'n_transitions':summary['n_transitions'],
                      'circular_null':summary['input_alignment_null']},indent=2))
