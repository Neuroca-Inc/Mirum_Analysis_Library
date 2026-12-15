"""Compare fixed-gate variance under timing conventions on a shared work path."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .provenance import digest
from .rhythm import F, stationary, evolve, events, envelope, interval


def candidate_cycles(edges, seconds, frequency=F):
    edges,seconds=np.asarray(edges,float),np.asarray(seconds,float)
    n=len(edges)
    if (n<2 or len(seconds)!=n or min(edges)<0 or not np.all(np.isfinite(edges))
            or not np.all(np.diff(seconds)>0) or not np.isfinite(frequency) or frequency<=0):
        raise ValueError('Invalid work path, frequency or clock')
    mu=np.cumsum(edges)/np.arange(1,n+1)
    w=np.divide(edges,mu,out=np.zeros(n),where=mu>0)
    work=np.cumsum(w)
    work-=work[0]
    if not work[-1]>0:
        raise ValueError('No positive work')
    span=(seconds[-1]-seconds[0])*frequency
    return dict(disabled=np.zeros(n),elapsed_reference=(seconds-seconds[0])*frequency,
                uniform_matched=np.linspace(0,span,n),work_matched=work*span/work[-1],
                work_once=frequency*work,work_twice=frequency**2*work)


def analyze(frame,clock_summary,replicas=128,seed=0):
    if replicas<1 or seed<0:
        raise ValueError('Require positive replicas and a nonnegative seed')
    cfg=clock_summary['calibration']
    obs=clock_summary['evaluation']
    x=interval(frame,(obs['start'],obs['stop']),['active_edges'])
    seconds=x.ts.values-cfg['time_origin']
    g=cfg['mean_gate']
    model=dict(n=cfg['population'],domain=cfg['domain'])
    curves=candidate_cycles(x.active_edges.values,seconds,cfg['frequency'])
    result=dict(replicas=replicas,seed=seed,quantiles=[.025,.5,.975],fixed_gate=g,
                start=obs['start'],stop=obs['stop'],calibration=cfg,cases={})
    phase=cfg['frequency']*(seconds[0]+cfg['shift_seconds'])
    initial=stationary(g,**model)
    for name,cycles in curves.items():
        u=np.full(len(cycles),g)
        if name!='disabled':
            u=g*(1+cfg['amplitude']*np.sin(2*np.pi*(phase+np.r_[cycles[0],cycles[:-1]])))
        bare=evolve(u,initial,**model)
        models=evolve(u,initial,replicas,seed,**model)
        result['cases'][name]=dict(cycles_in_record=cycles[-1],mean_ticks_per_cycle=(len(x)-1)/cycles[-1] if cycles[-1] else None,
            deterministic=events(bare),conditional=envelope(models))
    return result


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('table',type=Path)
    p.add_argument('rhythm',type=Path)
    p.add_argument('--seed',type=int,default=0)
    p.add_argument('--replicas',type=int,default=128)
    args=p.parse_args()
    cfg=json.loads(args.rhythm.read_bytes())
    if digest(args.table)!=cfg['source_sha256']:
        raise ValueError('Use the same table as the rhythm calibration')
    frame=pd.read_csv(args.table,low_memory=False,float_precision='round_trip')
    if digest(args.table)!=cfg['source_sha256']:
        raise ValueError('Table changed while reading')
    result=analyze(frame,cfg,args.replicas,args.seed)
    result['source_sha256']=cfg['source_sha256']
    print(json.dumps(result,allow_nan=False,indent=2))


if __name__=='__main__':
    main()
