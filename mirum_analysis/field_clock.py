"""Estimate field modulation from measured mean decay and compare clock coordinates."""
from __future__ import annotations

import argparse
from .provenance import digest
import json
from pathlib import Path
import numpy as np
import pandas as pd
from scipy.optimize import minimize_scalar
from scipy.stats import spearmanr

F = 0.02
BETA = 0.10


def require(cond, msg):
    if not cond:
        raise ValueError(msg)


def prior(x):
    return np.r_[np.nan, x[:-1]]


def contiguous(rows):
    k = np.flatnonzero(rows)
    return [idx for idx in np.split(k, np.where(np.diff(k) != 1)[0] + 1) if len(idx)]


def basis(x, f=F):
    phase = (2 * np.pi * f) * x
    return np.column_stack([np.ones(len(x)), np.sin(phase), np.cos(phase)])


def r2(obs, pred):
    return float(1 - np.mean((obs-pred)**2)/np.var(obs))


def harmonic(x, y, f=F):
    A = basis(x, f)
    b, _, rank, _ = np.linalg.lstsq(A, y, rcond=None)
    require(rank == 3 and np.var(y) > 0, "unresolved harmonic")
    pred = A@b
    return dict(n=len(y), offset=b[0], amplitude=np.hypot(*b[1:]),
                relative_amplitude=(np.hypot(*b[1:])/b[0] if b[0]>0 else None),
                shift_in_x_units=np.arctan2(b[2], b[1])/(2*np.pi*f),
                r2=r2(y, pred), rmse=np.sqrt(np.mean((y-pred)**2)))


def _fit(x, y, f):
    if len(y) < 4 or np.ptp(y) == 0:
        return None
    try:
        return harmonic(x, y, f)
    except ValueError:
        return None


def _rank(x, y):
    take = np.isfinite(x) & np.isfinite(y)
    if take.sum() < 2 or not np.ptp(x[take]) or not np.ptp(y[take]):
        return None
    return float(spearmanr(x[take], y[take]).statistic)


def score_interval_work(src, elapsed, idx, obs, f=F):
    # The per-block restart avoids carrying an assumed edge history through gaps.
    k = idx[1:]
    E = np.asarray(src['active_edges'], dtype=float)[idx]
    mu = np.cumsum(E) / np.arange(1, len(E)+1)
    w = np.divide(E, mu, out=np.zeros_like(E), where=mu > 0)
    work = np.cumsum(w)
    work -= work[0]
    t = elapsed[idx] - elapsed[idx[0]]
    require(np.all(np.diff(t)>0) and np.all(E>=0) and work[-1] > 0, 'time or edge data invalid')
    rate = t[-1]/work[-1]
    fixed = np.linspace(0, t[-1], len(t))
    dt = np.diff(t)
    records = {}
    # A separate offset is fitted in each block. Include both phase-read alignments.
    for label, coord in {'work_once':work, 'work_twice':work*f,
                         'work_endpoint_matched':work*rate,
                         'uniform_endpoint_matched':fixed, 'elapsed_seconds':t}.items():
        records[label] = dict(
            cycles=coord[-1]*f, at_least_one_period=bool(coord[-1]*f>=1),
            r2_before=(_fit(coord[:-1], obs[k], f) or {}).get('r2'),
            r2_after=(_fit(coord[1:], obs[k], f) or {}).get('r2'),
            centered_error_cycles=np.std(coord-t)*f)
    return dict(first=int(idx[0]), last=int(idx[-1]), elapsed_seconds=t[-1],
                paired_intervals=len(k), mean_seconds_per_tick=np.mean(dt),
                ticks_per_elapsed_cycle=1/(f*np.mean(dt)), seconds_per_work_unit=rate,
                dt_edge_spearman=_rank(dt,E[1:]), timing=records)


def frequency_check(x, y, k):
    # Raw upward crossings of the median within the first intact block.
    require(np.all(np.diff(k)==1), "crossing estimator requires contiguous data")
    mean0=np.median(y[k])
    rise=k[1:][(y[k[1:]]>mean0)&(y[k[:-1]]<=mean0)]
    require(len(rise)>4, 'need more than four rising cycles')
    times=x[rise-1]+(mean0-y[rise-1])*(x[rise]-x[rise-1])/(y[rise]-y[rise-1])
    period=np.median(np.diff(times))
    # Search one half Fourier bin either side of the empirical median period.
    width=0.5/np.ptp(x[k])
    result=minimize_scalar(lambda f:1-harmonic(x[k],y[k],f)['r2'],method='bounded',
                           bounds=(1/period-width,1/period+width),options={'xatol':1e-13})
    return dict(period=period, crossings=len(times), shortest_period=min(np.diff(times)),
                longest_period=max(np.diff(times)), best_hz=result.x,
                best_seconds_per_cycle=1/result.x, r2=1-result.fun)


def _growth(frame, m, w, x, use, f, phase, beta, domain, sensitivity,
            alpha, memory_factors, population, noise_half_width):
    """Optional model checks on observed quiet rows with positive gate."""
    scale = 1 + sensitivity * np.sin(2*np.pi*f*(x+phase))
    growth = alpha * (m*(1-m) - frame['firing_var'].to_numpy(dtype=float))
    field = frame['sie_gate'].to_numpy(dtype=float)
    use = use & np.isfinite(field) & (field > 0) & np.isfinite(growth) & (scale > 0)
    if use.sum() < 2:
        return None
    noise = (w[use]-m[use])/(field[use]*scale[use]) - domain*(growth[use]-beta*m[use])
    model = dict(n=int(use.sum()), observed_sd=float(np.std(noise)),
                 raw_average_shift_sd=float(np.std(scale[use]*noise)))
    if noise_half_width is not None:
        model['shared_uniform_sd'] = noise_half_width/np.sqrt(3.)
        if population is not None:
            model['per_cell_uniform_sd'] = noise_half_width/np.sqrt(3.*population)
    if 'a_mean' in frame:
        recorded=frame['a_mean'].to_numpy(dtype=float)
        pred=domain*scale*growth
        ok=use & np.isfinite(recorded)
        consecutive=ok & np.r_[False,ok[:-1]]
        check={}
        for decay in memory_factors:
            Y=(recorded-decay*prior(recorded))[consecutive]
            Z=(pred-decay*prior(pred))[consecutive]
            if len(Y) >= 2 and np.ptp(Y) and np.ptp(Z):
                check[str(decay)]=dict(n=len(Y),r2=r2(Y,Z),residual_sd=np.std(Y-Z),
                                       slope=np.polyfit(Z,Y,1)[0])
        model['growth_check']=check
    return model


def analyze(frame, *, period=1/F, beta=BETA, tick=None, time='ts', quiet_rows=5,
            domain=None, sensitivity=None, alpha=.25, memory_factors=(),
            population=None, noise_half_width=None):
    """Return clock fits and supported diagnostics for one ordered field table."""
    require(np.isfinite(period) and period > 0 and np.isfinite(beta) and beta > 0,
            'Period and beta must be finite and positive')
    require(isinstance(quiet_rows, int) and quiet_rows >= 1, 'Expected a positive quiet row count')
    require((domain is None) == (sensitivity is None), 'Supply both domain and sensitivity')
    if domain is not None:
        require(np.isfinite([domain,sensitivity,alpha,*memory_factors]).all() and domain > 0,
                'Invalid growth parameters')
        require(noise_half_width is None or np.isfinite(noise_half_width) and noise_half_width >= 0,
                'Invalid noise half width')
        require(population is None or isinstance(population,int) and population > 0,
                'Expected a positive population')
    f=1/period
    tick=tick or next((k for k in ('t','tick','endo_tick') if k in frame),None)
    required=(tick,time,'avg_weight','omega_mean')
    require(all(k in frame for k in required), 'Need a tick axis, timestamp, avg_weight and omega_mean')
    get=lambda key: frame[key].to_numpy(dtype=float)
    t,ts,w,omega=map(get,required)
    require(len(t)>0 and np.isfinite(t).all() and np.all(t==np.floor(t)) and np.all(np.diff(t)==1),
            'Use consecutive integer ticks with missing observations represented by empty cells')
    valid=np.isfinite(ts)&np.isfinite(w)&np.isfinite(omega)
    require(valid.any() and np.all(w[valid]>0) and np.all(np.diff(ts[valid])>0),
            'Expected increasing timestamps and positive mean weights')
    sections=contiguous(valid)
    pairs=valid & np.r_[False,valid[:-1]]
    elapsed=ts-ts[valid][0]
    x=prior(elapsed)
    m=prior(w)
    with np.errstate(divide='ignore', invalid='ignore'):
        y=-omega/(beta*m)
        alternate=-omega/(beta*w)
    require(pairs.sum()>=4 and np.isfinite(y[pairs]).all() and np.isfinite(alternate[pairs]).all(),
            'Need at least four valid adjacent tick pairs')
    fits={}
    for label,signal in [('previous_W',y),('current_W',alternate)]:
        fits[label]={name:_fit(coord[pairs],signal[pairs],f) for name,coord in
                     [('previous_seconds',x),('current_seconds',elapsed),('native_ticks',t)]}
    first=sections[0]
    quiet=quiet_run=np.zeros(len(t),dtype=bool)
    if 'ute_in_count' in frame:
        zero=(get('ute_in_count')==0)&valid
        quiet=pairs&zero
        quiet_run=pairs&(pd.Series(zero).rolling(quiet_rows).min().to_numpy()==1)
    coefs=_fit(x[quiet_run],y[quiet_run],f)
    train=np.intersect1d(np.flatnonzero(quiet_run),first)
    test=pairs & (t>t[first[-1]])
    holdout=None
    if test.sum()>=2 and np.ptp(y[test]) and _fit(x[train],y[train],f):
        b=np.linalg.lstsq(basis(x[train],f),y[train],rcond=None)[0]
        holdout=r2(y[test],basis(x[test],f)@b)
    blocks=[]
    if 'active_edges' in frame:
        edges=get('active_edges')
        for idx in contiguous(valid & np.isfinite(edges) & (edges>=0)):
            if len(idx)>5 and np.any(edges[idx[1:]]>0):
                row=score_interval_work({'active_edges':edges},elapsed,idx,y,f)
                row.update(first=int(t[idx[0]]),last=int(t[idx[-1]]))
                blocks.append(row)
    fit0=hz=None
    if len(first)>=7:
        try:
            fit0=frequency_check(x,y,first[1:])
        except ValueError:
            pass
    if fit0:
        width=.5/np.ptp(x[pairs])
        center=fit0['best_hz']
        gl=minimize_scalar(lambda freq:1-harmonic(x[pairs],y[pairs],freq)['r2'],method='bounded',
                           bounds=(center-width,center+width),options={'xatol':1e-13})
        if gl.success:
            hz=float(gl.x)
    growth=None
    if domain is not None and coefs and {'firing_var','sie_gate'}.issubset(frame):
        growth=_growth(frame,m,w,x,quiet,f,coefs['shift_in_x_units'],beta,domain,sensitivity,
                       alpha,memory_factors,population,noise_half_width)
    dt=(elapsed-x)[pairs]
    aux={}
    for key in ('phase','evt_phase','vt_walkers'):
        if key in frame:
            a=get(key)
            aux[key]=np.unique(a[valid & np.isfinite(a)]).tolist()
    if 'active_edges' in frame and 'active_synapses' in frame:
        prev=prior(get('active_synapses'))
        both=pairs & np.isfinite(edges) & np.isfinite(prev)
        aux['edge_counts_equal_prior_active_synapses']=dict(
            pairs=int(both.sum()),equal=int(np.sum(edges[both]==prev[both])))
    return dict(parameters=dict(tick=tick,time=time,period=period,beta=beta,quiet_rows=quiet_rows,
                                domain=domain,sensitivity=sensitivity,alpha=alpha,
                                memory_factors=list(memory_factors),population=population,
                                noise_half_width=noise_half_width),
                n_rows=len(t),n_usable=int(valid.sum()),n_pairs=int(pairs.sum()),
                missing_ranges=[[int(t[a[0]]),int(t[a[-1]])] for a in contiguous(~valid)],
                first_last_elapsed_seconds=elapsed[valid][-1],contiguous_seconds=dt.sum(),
                auxiliary=aux, intervals_spearman={key:_rank(dt,get(key)[pairs])
                    for key in ('active_edges','connectome_entropy','vt_coverage') if key in frame},
                fits=fits,omega_quiet=_fit(x[quiet],y[quiet],f),omega_quiet_run=coefs,
                first_block_crossing_estimator=fit0,fitted_hz=hz,
                fitted_seconds=1/hz if hz is not None else None,
                subsequent_blocks_fixed_harmonic=dict(train=len(train),test=int(test.sum()),r2=holdout),
                noise_check=growth,contiguous_blocks=blocks)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('table',type=Path)
    p.add_argument('--period',type=float,default=1/F)
    p.add_argument('--beta',type=float,default=BETA)
    p.add_argument('--tick')
    p.add_argument('--time',default='ts')
    p.add_argument('--quiet-rows',type=int,default=5)
    p.add_argument('--domain',type=float)
    p.add_argument('--sensitivity',type=float)
    p.add_argument('--alpha',type=float,default=.25)
    p.add_argument('--memory-factors',type=float,nargs='+',default=[])
    p.add_argument('--population',type=int)
    p.add_argument('--noise-half-width',type=float)
    args=vars(p.parse_args())
    table=args.pop('table')
    source=digest(table)
    result=analyze(pd.read_csv(table,float_precision='round_trip'),**args)
    require(source==digest(table),'Table changed during acquisition')
    print(json.dumps(dict(source_sha256=source,**result),indent=2,allow_nan=False))


if __name__=='__main__':
    main()
