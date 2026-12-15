"""Equal-cycle phase locking from irregularly sampled telemetry, offline.

Columns are a consecutive integer tick, a strictly increasing coordinate,
the reference signal and the target signals. The period is in units of that
coordinate. A positive lag means the reference peaks after the target.
"""
from __future__ import annotations
import argparse
from .provenance import digest, file_state
import json
from pathlib import Path
import numpy as np
import pandas as pd

TAU = 2*np.pi


def check(ok, msg):
    if not ok:
        raise ValueError(msg)


def units(z, scale):
    a = np.abs(z)
    check(np.all(a > 256*np.finfo(float).eps*scale),
          'phase undefined at numerical zero amplitude')
    return z/a


def layout(x, period, origin=None, *, minimum_cycles=2):
    """Include half-open cycles only when observations cover both boundaries."""
    check(len(x)>0 and np.isfinite(x).all() and (np.diff(x)>0).all(),
          'need strictly increasing, gap-free finite coordinates')
    check(period is not None and period>0 and np.isfinite(period), 'period must be positive and finite')
    check(origin is None or np.isfinite(origin),'cycle origin must be finite')
    start = x[0] if origin is None else origin+np.ceil((x[0]-origin)/period)*period
    count = np.floor((x[-1]-start)/period)
    check(count>=minimum_cycles, f'need at least {minimum_cycles} full cycles')
    check(count<=len(x)//4, 'fewer than four samples in a cycle')
    count = int(count)
    edge = start + period*np.arange(count+1)
    idx = np.searchsorted(x,edge)
    check(np.min(np.diff(idx))>3, 'fewer than four samples in a cycle')
    return edge,idx


def projection(theta):
    """Complex LS weights. sin coefficient + i cos coefficient = A exp(i phase)."""
    a = np.column_stack([np.ones(len(theta)),np.sin(theta),np.cos(theta)])
    check(np.linalg.matrix_rank(a)==3,'cycle is rank deficient')
    m = np.linalg.pinv(a)
    return m[1]+1j*m[2], a


def shift_fits(rev_fft, weights, lo, hi, offsets):
    # dot(w, roll(reference, offset)) by circular convolution for all desired offsets.
    kernel = np.zeros(len(rev_fft),complex)
    kernel[lo:hi] = weights
    return np.fft.ifft(np.fft.fft(kernel)*rev_fft)[offsets]


def null_stats(null, observed):
    # Equality tolerance keeps analytically identical constant phase rotations tied.
    n = len(null)
    ge = int(np.sum(null >= observed - 1.e-12))
    return dict(n=n, at_least_observed=ge, upper_tail=(ge+1)/(n+1),
                median=float(np.median(null)), q95=float(np.quantile(null,.95)),
                maximum=float(np.max(null)))


def measure(t, x, data, names=None, period=None, origin=None,
            seed=0, draws=4999, shift_count=0):
    t,x,y = (np.asarray(a,dtype=float) for a in (t,x,data))
    check(t.ndim==1 and x.ndim==1 and y.ndim==2, 'expected a tick vector, coordinate and signal matrix')
    names = list(names) if names is not None else [f'signal_{i+1}' for i in range(y.shape[1])]
    check(len(t)==len(x) and np.isfinite(t).all() and np.all(np.diff(t)==1)
          and np.all(t==np.floor(t)), 'need consecutive integer ticks')
    check(y.shape==(len(t),len(names)) and len(set(names))==len(names)>=2
          and np.isfinite(y).all(), 'need distinct complete signals')
    check(draws>=1 and shift_count>=0,'invalid null draw count')
    edges, idx = layout(x, period, origin)
    full = slice(idx[0],idx[-1])
    first = idx[0]
    t0,x0,Y = t[full],x[full],y[full]
    k = len(edges)-1
    n = len(Y)
    scales = np.max(np.abs(Y),axis=0)
    check(np.all(np.ptp(Y,axis=0)>0),'constant signal lacks phase')
    Y = Y-Y.mean(axis=0)
    idx -= first
    # Same nonzero offsets across pairs. Hold timestamps and all targets fixed.
    r1,r2,r3 = [np.random.default_rng(s) for s in np.random.SeedSequence(seed).spawn(3)]
    offsets = np.arange(1,n)
    if 0 < shift_count < n-1:
        offsets = np.sort(r1.choice(offsets,size=shift_count,replace=False))
    rev_fft = np.fft.fft(Y[:,0]).conj()
    observed = np.empty((k,len(names)),complex)
    shifted = np.empty((k,len(offsets)),complex)
    fit = np.empty((k,len(names)),float)
    rows=[]
    for j,(lo,hi) in enumerate(zip(idx[:-1],idx[1:])):
        within=Y[lo:hi]
        centered=within-within.mean(axis=0)
        check(np.all(np.ptp(within,axis=0)>0),'a cycle has a constant signal')
        theta=TAU*(x0[lo:hi]-edges[j])/period
        w,A = projection(theta)
        z=w@centered
        observed[j] = z
        # Orthogonalize against the intercept even for irregular sampling.
        pred=A[:,1:]@np.vstack([z.real,z.imag])
        pred -= pred.mean(axis=0)
        fit[j] = 1 - np.sum((centered-pred)**2,axis=0)/np.sum(centered**2,axis=0)
        shifted[j] = units(shift_fits(rev_fft,w,lo,hi,offsets),scales[0])
        rows.append(dict(number=j+1,first_tick=int(t0[lo]),last_tick=int(t0[hi-1]),n=int(hi-lo),
                         amplitude=np.abs(z).tolist(),phase_deg=np.rad2deg(np.angle(z)).tolist(),
                         fit_r2=fit[j].tolist()))
    u=units(observed,scales)
    # Applying one random phase per cycle preserves each local amplitude.
    rot=np.exp(1j*r2.uniform(-np.pi,np.pi,(draws,k)))
    # Preserve marginal phase concentration while breaking within-cycle pairing.
    order=np.array([r3.permutation(k) for _ in range(draws)])
    pairs={}
    for j,name in enumerate(names[1:],1):
        rel=u[:,j]*u[:,0].conj()
        m=np.mean(rel)
        plv=float(abs(m))
        lag=float(np.angle(m)) if plv>1e-12 else None
        loo=np.abs((np.sum(rel)-rel)/(k-1))
        global_null=np.abs(u[:,j]@shifted.conj()/k)
        random_null=np.abs(rot@rel/k)
        order_null=np.abs(u[order,0].conj()@u[:,j]/k)
        pairs[name]=dict(plv=plv, reference_lag_deg=None if lag is None else np.rad2deg(lag),
                         reference_lag_units=None if lag is None else period*lag/TAU,
                         leave_one_cycle_out_range=[float(loo.min()),float(loo.max())],
                         global_row_shift=null_stats(global_null,plv),
                         independent_cycle_phase=null_stats(random_null,plv),
                         permute_reference_cycle_order=null_stats(order_null,plv))
    return dict(signals=names,reference=names[0], lag_convention='positive when reference peaks later',
                lag_units='units of time column, modulo one period',
                basis='y = intercept + amplitude * sin(2*pi*x/period + phase)',
                first_tick=int(t[0]),last_tick=int(t[-1]),window_rows=len(t),
                observed_duration=x[-1]-x[0],period=period,cycle_count=k,rows_used=n,
                excluded_at_start=int(first),excluded_at_end=int(len(t)-first-n),
                cycle_start=float(edges[0]),cycle_end_exclusive=float(edges[-1]),
                seed=seed,global_row_shifts_exhaustive=bool(len(offsets)==n-1),
                signal_summaries={s:dict(phase_concentration=abs(u[:,j].mean()),
                                          median_amplitude=np.median(np.abs(observed[:,j])),
                                          median_fit_r2=np.median(fit[:,j])) for j,s in enumerate(names)},
                pairs=pairs, cycles=rows)


def table_arguments(parser, signal_help):
    parser.add_argument('table',type=Path)
    parser.add_argument('--first',type=int)
    parser.add_argument('--last',type=int)
    parser.add_argument('--tick-column',default='t')
    parser.add_argument('--time-column',default='ts')
    parser.add_argument('--period',type=float,required=True)
    parser.add_argument('--origin',type=float,help='coordinate of a boundary, default first selected row')
    parser.add_argument('--signals',nargs='+',required=True,help=signal_help)


def read_table(path, signals, *, tick_column='t', time_column='ts', first=None, last=None):
    """Read one continuous interval in recorded order and bind it to its original bytes."""
    path=Path(path)
    before=file_state(path)
    fingerprint=digest(path)
    columns=list(dict.fromkeys([tick_column,time_column,*signals]))
    frame=pd.read_csv(path,float_precision='round_trip',usecols=columns)
    check(before==file_state(path),'input changed while reading')
    ticks=frame[tick_column]
    lo=ticks.min() if first is None else first
    hi=ticks.max() if last is None else last
    rows=frame[ticks.between(lo,hi)]
    t=rows[tick_column].to_numpy()
    check(len(rows)>0 and t[0]==lo and t[-1]==hi and np.isfinite(t).all()
          and np.all(t==np.floor(t)) and np.all(np.diff(t)==1),
          'need consecutive integer ticks throughout the requested interval')
    return fingerprint,rows


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    table_arguments(p,'reference followed by targets')
    p.add_argument('--seed',type=int,default=0)
    p.add_argument('--draws',type=int,default=4999)
    p.add_argument('--shift-count',type=int,default=0,help='0 enumerates all nonzero rotations')
    a=p.parse_args(argv)
    fingerprint,rows=read_table(a.table,a.signals,tick_column=a.tick_column,
                               time_column=a.time_column,first=a.first,last=a.last)
    result=measure(rows[a.tick_column],rows[a.time_column],rows[a.signals],a.signals,a.period,
                   a.origin,a.seed,a.draws,a.shift_count)
    print(json.dumps(dict(source_sha256=fingerprint,tick_column=a.tick_column,
                          time_column=a.time_column,**result),indent=2,allow_nan=False))


if __name__=='__main__':
    main()
