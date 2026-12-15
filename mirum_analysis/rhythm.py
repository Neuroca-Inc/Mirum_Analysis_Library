"""Predict field variance on a selected interval from an earlier calibration interval."""
import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import welch

from .field_clock import harmonic, r2
from .provenance import digest, fresh

D, F, AMP, N, GROW, LOSS, NOISE = 1.15625, .02, .5, 1000, .25, .1, .02


def coefficients(u, n=N, domain=D):
    a = 1 - (GROW - LOSS)*domain*u
    s2 = (NOISE*u)**2/3
    return a*a, (1-1/n)*s2


def stationary(u, n=N, domain=D):
    A, B = coefficients(u, n, domain)
    if not 0 <= A < 1:
        raise ValueError('Mean gate must give a stable stationary field')
    return B/(1-A)


def step_variance(v, A, B, n=N):
    """Conditional variance given the current population variance and uniform noise."""
    s2 = B/(1-1/n)
    return 4*A*v*s2/n + (1-1/n)**2/n*(9/5-(n-3)/(n-1))*s2**2


def evolve(drive, initial, replicas=0, seed=0, *, n=N, domain=D):
    A,B = coefficients(np.asarray(drive, dtype=float), n, domain)
    rng = np.random.default_rng(seed)
    v = np.empty((len(A), replicas or 1))
    v[0] = initial
    for i in range(len(A)-1):
        v[i+1] = A[i]*v[i]+B[i]
        if replicas:
            v[i+1] += np.sqrt(step_variance(v[i], A[i], B[i], n))*rng.normal(size=replicas)
    if not np.all(np.isfinite(v)) or np.min(v)<0:
        raise ValueError('Invalid variance in moment approximation')
    return v if replicas else v[:,0]


def beta(x):
    f,p = welch(x, nperseg=min(1024,len(x)), axis=0)
    use = (f>=.005)&(f<=.15)
    if use.sum()<3 or not np.all(p[use]>0):
        return None
    return -np.polyfit(np.log10(f[use]),np.log10(p[use]),1)[0]


def spans(mask):
    edges = np.diff(np.r_[0,mask,0].astype(int))
    return np.flatnonzero(edges==1), np.flatnonzero(edges==-1)


def events(x):
    hi = x>np.quantile(x,.75)
    i,j = spans(hi)
    durations = j-i
    return dict(events=len(i),longest=int(max(durations,default=0)),above=int(hi.sum()),
                ge50_events=int(sum(durations>=50)),ge50_ticks=int(durations[durations>=50].sum()))


def correlation(x,y):
    if len(x)<2 or np.ptp(x)==0 or np.ptp(y)==0:
        return None
    return float(np.corrcoef(x,y)[0,1])


def score(x,p):
    b=beta(p) if np.ptp(p)>1e-18 else None
    return dict(r2=r2(x,p),correlation=correlation(x,p) if b is not None else None,
                rmse=float(np.mean((x-p)**2)**.5),beta=b,**events(p))


def q(x):
    return None if x is None else np.quantile(x,[.025,.5,.975]).tolist()


def envelope(v):
    ev = [events(x) for x in v.T]
    return dict(beta=q(beta(v)),**{k:q([r[k] for r in ev]) for k in ev[0]})


def interval(frame, bounds, fields):
    """Select a closed-open interval without interpolating absent records."""
    start, stop = map(int, bounds)
    if stop<=start:
        raise ValueError('Expected increasing tick bounds')
    if 't' not in frame and 'tick' in frame:
        frame=frame.rename(columns={'tick':'t'})
    missing={'t','ts',*fields}-set(frame)
    if missing:
        raise ValueError('Missing columns '+', '.join(sorted(missing)))
    part=frame[(frame.t>=start)&(frame.t<stop)]
    if len(part)!=stop-start or not np.array_equal(part.t,np.arange(start,stop)):
        raise ValueError('Each interval needs consecutive, unique tick rows in order')
    if 'tick' in part and not np.array_equal(part.tick,part.t):
        raise ValueError('Conflicting tick columns')
    if not np.isfinite(part[['ts',*fields]].to_numpy(dtype=float)).all():
        raise ValueError('Incomplete interval')
    if not np.all(np.diff(part.ts)>0):
        raise ValueError('Timestamps must increase')
    return part


def analyze(frame, replicas=256, seed=0, *, fit, evaluate, warmup=0, frequency=F,
            amplitude=AMP, population=N, domain=D):
    """Use only the fit interval for phase and gate calibration."""
    if (not np.isfinite([frequency,amplitude,domain]).all() or frequency<=0 or
        not 0<=amplitude<=1 or domain<=0 or population<2 or replicas<1 or seed<0):
        raise ValueError('Invalid model or ensemble parameters')
    fields=['avg_weight','omega_mean','sie_gate']
    train=interval(frame,fit,fields+['ute_in_count'])
    mid=interval(frame,evaluate,fields+['firing_var'])
    if fit[1]>evaluate[0] or train.ts.iloc[-1]>=mid.ts.iloc[0]:
        raise ValueError('Calibration must precede evaluation')
    if len(mid)<4 or not 0<=warmup<len(train):
        raise ValueError('Need a retained calibration gate and at least four evaluation ticks')
    for part in (train,mid):
        if (part.avg_weight<=0).any() or not part.sie_gate.between(0.,1.).all():
            raise ValueError('Expected positive field means and gates in [0,1]')
    t0=float(train.ts.iloc[0])
    cal_t=train.ts.values[:-1]-t0
    cal_y=-train.omega_mean.values[1:]/(LOSS*train.avg_weight.values[:-1])
    subset=train.ute_in_count.eq(0).rolling(5).min().values[1:]==1
    if sum(subset)<3:
        raise ValueError('Need at least three complete five-row quiet observations')
    phase=harmonic(cal_t[subset],cal_y[subset],frequency)['shift_in_x_units']
    g0=float(train.sie_gate.iloc[warmup:].mean())
    # Use the evaluation opening timestamp at its first row, without borrowing a prior sample.
    t=mid.ts.values-t0
    m=1+amplitude*np.sin(2*np.pi*frequency*(np.r_[t[0],t[:-1]]+phase))
    g=mid.sie_gate.values
    f=mid.firing_var.to_numpy(dtype=float)
    if min(f)<0 or not np.ptp(f):
        raise ValueError('Need varying nonnegative field variance')
    actual=np.empty_like(f)
    actual[1:]=-mid.omega_mean.values[1:]/(LOSS*domain*mid.avg_weight.values[:-1])
    actual[0]=m[0]
    model=dict(n=population,domain=domain)
    initial=stationary(g0,**model)
    drives=dict(constant=np.full_like(m,g0),gate_only=g,clock_only=m*g0,
                clock_and_gate=m*g,inferred_and_gate=actual*g,opposite_phase=(2-m)*g0)
    predictions={k:evolve(u,initial,**model) for k,u in drives.items()}
    y=predictions['clock_and_gate']
    bare=predictions['clock_only']
    a,b=coefficients(m*g,**model)
    sigma=np.sqrt(step_variance(f[:-1],a[:-1],b[:-1],population))
    z=np.divide(f[1:]-a[:-1]*f[:-1]-b[:-1],sigma,out=np.full_like(sigma,np.nan),where=sigma>0)
    valid=z[np.isfinite(z)]
    consecutive=np.isfinite(z[1:])&np.isfinite(z[:-1])
    hi=f>np.quantile(f,.75)
    yp=y>np.quantile(y,.75)
    i,j=spans(hi)
    longest=int(np.argmax(j-i)) if len(i) else None
    ix=slice(i[longest],j[longest]) if len(i) else None
    residual=f-y
    # Assess time alignment by rolling only the fixed-gate envelope in tick space.
    auto=np.fft.irfft(np.fft.rfft(f)*np.fft.rfft(bare).conj(),n=len(f))
    rolls=1-(f@f+bare@bare-2*auto)/np.sum((f-f.mean())**2)
    if not np.isclose(rolls[0],r2(f,bare)):
        raise ArithmeticError('Circular-shift check')
    has=lambda name:name in mid and np.isfinite(mid[name].to_numpy(dtype=float)).all()
    results=dict(
        calibration=dict(start=int(fit[0]),stop=int(fit[1]),warmup=warmup,time_origin=t0,
                         quiet_five_n=int(subset.sum()),shift_seconds=phase,mean_gate=g0,
                         initial_variance=initial,population=population,domain=domain,
                         frequency=frequency,amplitude=amplitude),
        evaluation=dict(start=int(evaluate[0]),stop=int(evaluate[1]),pairs=len(f)-1,
            gate_lag1_exact=int(sum(g[1:]==mid.sie_v2_valence_01.values[:-1])) if has('sie_v2_valence_01') else None,
            gate_modulation_r=correlation(g[1:],m[1:]),
            omega_factor_r2=r2(actual[1:],m[1:]) if np.ptp(actual[1:]) else None,
            input_ticks=int(mid.has_input.sum()) if has('has_input') else None),
        recorded=dict(beta=beta(f),std=float(np.std(f)),**events(f)),
        predictors={k:score(f,v) for k,v in predictions.items()},
        clock_only_shift=dict(q025_median_q975=q(rolls[1:]),at_least_observed=int(sum(rolls[1:]>=rolls[0])),nonzero_shifts=len(f)-1),
        overlap=dict(common=int((hi&yp).sum()),clock_alone=int((hi&(bare>np.quantile(bare,.75))).sum()),out_of=int(hi.sum()),
            longest_first=int(mid.t.iloc[ix.start]) if ix else None,longest_last=int(mid.t.iloc[ix.stop-1]) if ix else None,
            longest_overlap=int(yp[ix].sum()) if ix else None,
            event_starts_within_one_residual_sd_of_predicted_threshold=int(sum(abs(y[i]-np.quantile(y,.75))<np.std(residual))),
            event_starts=int(len(i))),
        residual=dict(beta=beta(residual),sd=float(np.std(residual)),**events(residual)),
        standardized_innovation=dict(n=len(valid),mean=float(valid.mean()) if len(valid) else None,
            sd=float(valid.std()) if len(valid) else None,lag1=correlation(z[1:][consecutive],z[:-1][consecutive]),
            beta=beta(valid) if len(valid)==len(z) else None),
        finite_population=dict(replicas=replicas,seed=seed,quantiles=[.025,.50,.975],
            distributions={k:envelope(evolve(drives[k],initial,replicas,seed,**model)) for k in ('constant','gate_only','clock_only','clock_and_gate')}))
    table=pd.DataFrame(dict(tick=mid.t.values,seconds=t,gate=g,firing_var=f,clock=m,estimated=actual,**predictions,
        residual=residual,z_before_update=np.r_[z,np.nan],observed_above=hi,estimated_above=yp))
    return results,table


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('csv',type=Path)
    p.add_argument('out',type=Path)
    for name in ('fit','evaluate'):
        p.add_argument('--'+name,nargs=2,type=int,metavar=('START','STOP'),required=True)
    for name,kind,default in [('warmup',int,0),('frequency',float,F),('domain',float,D),
                              ('amplitude',float,AMP),('population',int,N),('seed',int,0),('replicas',int,256)]:
        p.add_argument('--'+name,type=kind,default=default)
    args=vars(p.parse_args())
    src,out=args.pop('csv'),args.pop('out')
    sha=digest(src)
    frame=pd.read_csv(src,float_precision='round_trip',low_memory=False)
    if sha!=digest(src):
        raise ValueError('Input changed while reading')
    result,table=analyze(frame,**args)
    result['source_sha256']=sha
    with fresh(out) as stage:
        (stage/'result.json').write_text(json.dumps(result,allow_nan=False,indent=2)+'\n',encoding='utf-8')
        table.to_csv(stage/'prediction.csv',index=False)


if __name__=='__main__':
    main()
