#!/usr/bin/env python3
"""Read-only IAAFT null ensemble for an explicitly selected continuous trace.

Null model preserves exact marginal distribution and approximately matches
power spectrum, so avalanche differences beyond these constraints can be tested.
Results are exploratory unless the test plan was registered in advance.
"""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import numpy as np
import pandas as pd
from mirum_criticality_probe import iaaft_surrogate, describe, digest, detect_avalanches_excess

FIELDS={
    'psd_beta': lambda row:row['psd_beta'],
    'n_avalanches':lambda row:row['n_avalanches'],
    'maximum_duration_endo_ticks':lambda row:row['maximum_duration_endo_ticks'],
    'size_alpha':lambda row:row['size_tail']['alpha'],
    'duration_alpha':lambda row:row['duration_tail_continuous_approx']['alpha']
}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input',type=Path,required=True)
    parser.add_argument('--signal-column',required=True)
    parser.add_argument('--endo-tick-column',required=True)
    parser.add_argument('--start-endo-tick',type=int,required=True)
    parser.add_argument('--end-endo-tick',type=int,required=True)
    parser.add_argument('--null-count',type=int,default=64)
    parser.add_argument('--iaaft-iterations',type=int,default=100)
    parser.add_argument('--q',type=float,default=.75)
    parser.add_argument('--sensitivity-quantiles',type=float,nargs='+',default=[.65,.70,.75,.80,.85])
    parser.add_argument('--fmin',type=float,default=.005)
    parser.add_argument('--fmax',type=float,default=.15)
    parser.add_argument('--nperseg',type=int,default=1024)
    parser.add_argument('--min-tail',type=int,default=50)
    parser.add_argument('--seed',type=int,default=91332)
    parser.add_argument('--output-json',type=Path)
    args=parser.parse_args()
    if args.null_count < 19:raise ValueError('At least 19 surrogates for empirical p <= 0.05 resolution')
    data=pd.read_csv(args.input,usecols=[args.endo_tick_column,args.signal_column])
    data=data[data[args.endo_tick_column].between(args.start_endo_tick,args.end_endo_tick)].sort_values(args.endo_tick_column)
    ticks=data[args.endo_tick_column].to_numpy(float)
    x=data[args.signal_column].to_numpy(float)
    if len(x)<128 or not np.isfinite(x).all() or not np.all(np.diff(ticks)==1):
        raise ValueError('Selected trace must be complete and contiguous')
    settings=dict(quantile=args.q,fmin=args.fmin,fmax=args.fmax,nperseg=args.nperseg,minimum_tail=args.min_tail)
    original=describe(x,**settings)
    rng=np.random.default_rng(args.seed)
    null_signals=[iaaft_surrogate(x,rng,args.iaaft_iterations) for _ in range(args.null_count)]
    nulls=[describe(s,**settings) for s in null_signals]
    source_amp=np.abs(np.fft.rfft(x))
    amp_fidelity=np.asarray([np.linalg.norm(np.abs(np.fft.rfft(y))-source_amp)/np.linalg.norm(source_amp)
                             for y in null_signals])
    sensitivity={}
    for q in args.sensitivity_quantiles:
        if not 0<q<1:raise ValueError('invalid sensitivity quantile')
        obs_durations,_=detect_avalanches_excess(x,float(np.quantile(x,q)))
        comparison=[detect_avalanches_excess(y,float(np.quantile(y,q)))[0] for y in null_signals]
        observed={'count':len(obs_durations),'max_duration':int(max(obs_durations,default=0))}
        for metric,key in [('count','n_avalanches'),('max_duration','maximum_duration_endo_ticks')]:
            dist=np.asarray([len(d) if metric=='count' else int(max(d,default=0)) for d in comparison],float)
            actual=observed[metric]
            low=(np.count_nonzero(dist<=actual)+1)/(len(dist)+1)
            high=(np.count_nonzero(dist>=actual)+1)/(len(dist)+1)
            observed[key]={'original':actual, 'null_q05':float(np.quantile(dist,.05)),
                           'null_median':float(np.median(dist)), 'null_q95':float(np.quantile(dist,.95)),
                           'exploratory_two_sided_p':float(min(1,2*min(low,high)))}
        sensitivity[str(q)]= {k:observed[k] for k in ('n_avalanches','maximum_duration_endo_ticks')}
    tests={}
    for key,fn in FIELDS.items():
        obs=fn(original)
        if obs is None:
            tests[key]={'status':'missing_original_estimate'}
            continue
        dist=np.asarray([fn(record) for record in nulls if fn(record) is not None],float)
        if len(dist)<args.null_count*0.8:
            tests[key]={'status':'insufficient_null_estimates','n_valid':int(len(dist))}
            continue
        le=(int(np.sum(dist<=obs))+1)/(len(dist)+1)
        ge=(int(np.sum(dist>=obs))+1)/(len(dist)+1)
        tests[key]={
            'original':float(obs),'null_valid':int(len(dist)),
            'null_q05':float(np.quantile(dist,.05)),'null_median':float(np.median(dist)),
            'null_q95':float(np.quantile(dist,.95)),
            'empirical_p_two_sided':float(min(1.0,2*min(le,ge))),
            'empirical_p_original_greater':float(ge),
            'empirical_p_original_smaller':float(le)
        }
    result={'interpretation':'exploratory matched-linear-structure null, not a learning test',
            'source_sha256':digest(args.input),'signal_column':args.signal_column,
            'input_tick_column':args.endo_tick_column,'coordinate':'endo_tick',
            'endo_tick_start':int(ticks[0]),'endo_tick_end':int(ticks[-1]),
            'n_endo_ticks':int(len(x)), 'null_count':args.null_count,
            'iterations_per_surrogate':args.iaaft_iterations,'seed':args.seed,
            'settings':settings,'tests':tests,
            'sensitivity_quantiles':sensitivity,
            'iaaft_relative_amplitude_error':{'q05':float(np.quantile(amp_fidelity,.05)),
             'median':float(np.median(amp_fidelity)), 'q95':float(np.quantile(amp_fidelity,.95)),
             'max':float(np.max(amp_fidelity))}}
    s=json.dumps(result,indent=2,sort_keys=True)+'\n'
    if args.output_json:
        args.output_json.parent.mkdir(exist_ok=True,parents=True)
        args.output_json.write_text(s,encoding='utf-8')
    print(s)

if __name__=='__main__':main()
