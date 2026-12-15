#!/usr/bin/env python3
"""Read-only, endogenous-tick-indexed Mirum criticality/actuation probe.

External scientific telemetry analysis only: not a runtime component, training
system, engram, or causal control signal. Explicitly select input files and
columns; do not infer a runtime schema or interpolate missing samples.

Uses the same Welch/avalanche/continuous-tail methods as the February 2026
Emergent Criticality paper, with added block-shuffle and optional event-aligned
circular-shift controls. Paper's ten-ticks/s calibration is expressed here as
cycles per endogenous tick; no exogenous clock drives the organism.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from scipy.signal import welch


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def detect_avalanches_excess(values: np.ndarray, threshold: float) -> tuple[np.ndarray, np.ndarray]:
    values = np.asarray(values, dtype=float)
    above = values > threshold
    starts = np.flatnonzero(above & ~np.r_[False, above[:-1]])
    ends = np.flatnonzero(above & ~np.r_[above[1:], False]) + 1
    durations = (ends - starts).astype(float)
    sizes = np.array([np.sum(values[a:b] - threshold) for a,b in zip(starts,ends)], dtype=float)
    return durations, sizes


def tail_fit(values: np.ndarray, minimum_tail: int, minimum_xmin: float = 0.0) -> dict:
    values = np.asarray(values, dtype=float)
    values = values[np.isfinite(values) & (values > 0)]
    best = None
    for xmin in np.unique(values):
        if xmin < minimum_xmin:
            continue
        tail = np.sort(values[values >= xmin])
        n = len(tail)
        if n < minimum_tail:
            continue
        denominator = np.sum(np.log(tail / xmin))
        if not np.isfinite(denominator) or denominator <= 0:
            continue
        alpha = 1.0 + n / denominator
        ks = float(np.max(np.abs((np.arange(1,n+1)/n) - (1.0-(xmin/tail)**(alpha-1.0)))))
        if best is None or ks < best['ks']:
            best = {'alpha':float(alpha), 'xmin':float(xmin), 'n_tail':int(n), 'ks':ks}
    return best or {'alpha':None, 'xmin':None, 'n_tail':0, 'ks':None}


def psd(values: np.ndarray, fmin: float, fmax: float, nperseg: int) -> tuple[float, np.ndarray, np.ndarray]:
    f,p = welch(values, fs=1.0, nperseg=min(nperseg,len(values)))
    band = (f >= fmin) & (f <= fmax) & np.isfinite(p) & (p > 0)
    if np.count_nonzero(band) < 3:
        raise ValueError('Frequency band has fewer than 3 fitted points; check window length and parameters')
    beta = -float(np.polyfit(np.log(f[band]),np.log(p[band]),1)[0])
    return beta,f,p


def block_shuffle(values: np.ndarray, block_length: int, rng: np.random.Generator) -> np.ndarray:
    if block_length < 2 or len(values) // block_length < 4:
        raise ValueError('Block shuffle requires >=4 blocks and block_length >=2')
    n = (len(values) // block_length) * block_length
    blocks = values[:n].reshape(-1,block_length)
    return np.r_[blocks[rng.permutation(len(blocks))].ravel(), values[n:]]


def iaaft_surrogate(values: np.ndarray, rng: np.random.Generator, iterations: int) -> np.ndarray:
    """Iterative amplitude adjusted Fourier surrogate.

    Preserves the exact observed marginal distribution and approximately
    preserves the Fourier amplitude spectrum. It removes original phase
    organization while retaining a matched linear autocorrelation structure.
    """
    if iterations < 1:
        raise ValueError('IAAFT iterations must be positive')
    x = np.asarray(values, dtype=float)
    amplitudes = np.abs(np.fft.rfft(x))
    marginal = np.sort(x)
    surrogate = rng.permutation(x)
    for _ in range(iterations):
        transformed = np.fft.rfft(surrogate)
        phased = np.fft.irfft(amplitudes * np.exp(1j * np.angle(transformed)), n=len(x))
        ranks = np.argsort(phased,kind='stable')
        surrogate[ranks] = marginal
    return surrogate


def describe(values: np.ndarray, *, quantile: float, fmin: float, fmax: float, nperseg: int, minimum_tail: int) -> dict:
    beta,_,_ = psd(values,fmin,fmax,nperseg)
    threshold = float(np.quantile(values,quantile))
    dur,size = detect_avalanches_excess(values,threshold)
    return {'psd_beta': beta, 'quantile': float(quantile), 'threshold': threshold,
            'n_avalanches':int(len(dur)), 'maximum_duration_endo_ticks': int(max(dur,default=0)),
            'size_tail':tail_fit(size,minimum_tail),
            'duration_tail_continuous_approx':tail_fit(dur,minimum_tail,minimum_xmin=3.0)}


def isolated_events(event_mask: np.ndarray, radius: int) -> np.ndarray:
    positions = np.flatnonzero(event_mask)
    positions = positions[(positions >= radius) & (positions < len(event_mask)-radius)]
    if len(positions) == 0:
        return positions
    all_positions = np.flatnonzero(event_mask)
    # Do not count overlapping +/- radius event neighborhoods as independent.
    keep = [k for k in positions if np.count_nonzero(np.abs(all_positions-k) <= 2*radius)==1]
    return np.asarray(keep,dtype=int)


def event_alignment(values: np.ndarray, event_mask: np.ndarray, radius: int, seed: int, n_shifts: int) -> dict:
    if radius < 1 or len(values) <= 4*radius+1:
        raise ValueError('Event radius incompatible with the segment length')
    positions = isolated_events(event_mask,radius)
    result = {'events_total':int(np.count_nonzero(event_mask)),'isolated_interior_events':int(len(positions)),
              'radius_endo_ticks':radius}
    if len(positions)<5:
        result.update({'status':'insufficient_events','delta_post_minus_pre':None,'circular_shift_p_two_sided':None})
        return result

    def effect(positions_: np.ndarray) -> float:
        if not len(positions_):return float('nan')
        return float(np.mean([np.mean(values[k+1:k+radius+1])-np.mean(values[k-radius:k]) for k in positions_]))

    observed = effect(positions)
    rng = np.random.default_rng(seed)
    deltas=[]
    for _ in range(n_shifts):
        shift=int(rng.integers(2*radius+1,len(values)-(2*radius+1)))
        shifted = np.roll(event_mask,shift)
        shifted_positions=isolated_events(shifted,radius)
        if len(shifted_positions)>=5:
            deltas.append(effect(shifted_positions))
    arr = np.asarray(deltas,dtype=float)
    p = (1+int(np.sum(np.abs(arr)>=abs(observed))))/(1+len(arr)) if len(arr) else None
    result.update({'status':'exploratory_observation','delta_post_minus_pre':observed,
                   'circular_shift_p_two_sided':p, 'null_valid_shifts':len(arr),
                   'null_delta_mean':float(np.mean(arr)) if len(arr) else None})
    return result


def analyze(input_file: Path, *, signal_column: str, tick_column: str, start: int|None, end: int|None,
            event_column: str|None, q:float, fmin:float, fmax:float, nperseg:int,
            min_tail:int, seed:int, block_length:int, iaaft_iterations:int, radius:int, shifts:int) -> dict:
    if not (0 < q < 1):raise ValueError('q must be between 0 and 1')
    if not (0 < fmin < fmax < 0.5):raise ValueError('frequency band must be in (0, 0.5) cycles per endogenous tick')
    columns = [tick_column,signal_column]+([event_column] if event_column else [])
    if input_file.suffix == '.jsonl':
        data = pd.read_json(input_file,lines=True)
        data=data[columns]
    else:
        data = pd.read_csv(input_file,usecols=lambda c:c in set(columns))
    missing=[c for c in columns if c not in data]
    if missing:raise ValueError('Missing telemetry columns: '+repr(missing))
    if data[tick_column].isna().any():raise ValueError('Missing endogenous tick labels')
    selected=data.copy()
    if start is not None:selected=selected[selected[tick_column]>=start]
    if end is not None:selected=selected[selected[tick_column]<=end]
    selected=selected.sort_values(tick_column)
    ticks=selected[tick_column].to_numpy(dtype=float)
    if len(ticks)<128:raise ValueError('At least 128 contiguous endogenous ticks are needed')
    if not np.all(np.diff(ticks)==1):
        raise ValueError('Selected series has missing/duplicate/nonunit endogenous ticks; choose a contiguous segment')
    x=pd.to_numeric(selected[signal_column],errors='coerce').to_numpy(float)
    if not np.isfinite(x).all():raise ValueError('Signal has missing or nonfinite values; choose a complete segment (no interpolation)')
    if np.std(x)<=np.finfo(float).eps:raise ValueError('Signal lacks variation')
    rng=np.random.default_rng(seed)
    iid=rng.permutation(x)
    block=block_shuffle(x,block_length,rng)
    iaaft=iaaft_surrogate(x,rng,iaaft_iterations)
    config={'q':q,'frequency_band_cycles_per_endo_tick':[fmin,fmax],
            'nperseg_endo_ticks':nperseg,'minimum_tail':min_tail,'surrogate_seed':seed,
            'block_length_endo_ticks':block_length,'iaaft_iterations':iaaft_iterations,'event_radius_endo_ticks':radius,'event_shifts':shifts}
    results={'source_path':str(input_file), 'source_sha256':digest(input_file), 'signal_column':signal_column,
             'input_tick_column':tick_column,'coordinate':'endo_tick',
             'endo_tick_start':int(ticks[0]),'endo_tick_end':int(ticks[-1]),
             'n_endo_ticks':len(x), 'configuration':config,
             'original':describe(x,quantile=q,fmin=fmin,fmax=fmax,nperseg=nperseg,minimum_tail=min_tail),
             'iid_shuffle':describe(iid,quantile=q,fmin=fmin,fmax=fmax,nperseg=nperseg,minimum_tail=min_tail),
             'block_shuffle':describe(block,quantile=q,fmin=fmin,fmax=fmax,nperseg=nperseg,minimum_tail=min_tail),
             'iaaft_surrogate':describe(iaaft,quantile=q,fmin=fmin,fmax=fmax,nperseg=nperseg,minimum_tail=min_tail)}
    if event_column:
        e=pd.to_numeric(selected[event_column],errors='coerce').to_numpy(float)
        if not np.isfinite(e).all():raise ValueError('Event column has nonfinite values')
        if not np.all(np.isin(e,[0,1])):raise ValueError('Event column must be binary 0/1')
        results['event_column']=event_column
        results['event_alignment']=event_alignment(x,e.astype(bool),radius,seed,shifts)
    return results


def main()->int:
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--input',required=True,type=Path)
    parser.add_argument('--signal-column',required=True)
    parser.add_argument('--endo-tick-column',required=True)
    parser.add_argument('--start-endo-tick',type=int)
    parser.add_argument('--end-endo-tick',type=int)
    parser.add_argument('--event-column')
    parser.add_argument('--q',type=float,default=0.75)
    parser.add_argument('--fmin-cycles-per-endo-tick',type=float,default=0.005)
    parser.add_argument('--fmax-cycles-per-endo-tick',type=float,default=0.15)
    parser.add_argument('--nperseg',type=int,default=1024)
    parser.add_argument('--min-tail',type=int,default=50)
    parser.add_argument('--seed',type=int,default=0)
    parser.add_argument('--block-length',type=int,default=32)
    parser.add_argument('--iaaft-iterations',type=int,default=100)
    parser.add_argument('--event-radius',type=int,default=10)
    parser.add_argument('--event-shifts',type=int,default=200)
    parser.add_argument('--output-json',type=Path)
    args=parser.parse_args()
    r=analyze(args.input,signal_column=args.signal_column,tick_column=args.endo_tick_column,
              start=args.start_endo_tick,end=args.end_endo_tick,event_column=args.event_column,
              q=args.q,fmin=args.fmin_cycles_per_endo_tick,fmax=args.fmax_cycles_per_endo_tick,
              nperseg=args.nperseg,min_tail=args.min_tail,seed=args.seed,
              block_length=args.block_length,iaaft_iterations=args.iaaft_iterations,radius=args.event_radius,shifts=args.event_shifts)
    serialized=json.dumps(r,indent=2,sort_keys=True,allow_nan=False)+'\n'
    if args.output_json:
        args.output_json.parent.mkdir(parents=True,exist_ok=True)
        args.output_json.write_text(serialized,encoding='utf-8')
    print(serialized)
    return 0

if __name__=='__main__':raise SystemExit(main())
