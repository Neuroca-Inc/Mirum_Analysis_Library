"""Compare two historical spectral and avalanche instruments on the same ticks.

This module only consumes ordered scalar rows. See docs/scaling.md for the
estimator lineage, sample budgets, control design and interpretation.
"""
from __future__ import annotations

import math
from numbers import Integral

import numpy as np
from scipy.signal import welch

from .dynamics_core import avalanche_runs, iaaft, spectrum, tail_fit

_SIGNALS = ("firing_var", "pulse_spikes", "active_edges")
_WIDTH = 900
_MIN = 128
_MAX_SEGMENTS = 4
_MAX_BLOCKS = 16
_SCAN_LIMIT = 16384
_MAX_EVENTS = 2048
_MAX_CONTROL = 16384
_Q = (.0, .025, .5, .975, 1.)


def _number(value):
    try:
        v = float(value)
    except (TypeError, ValueError, OverflowError):
        return math.nan
    return v if abs(v) <= 1e100 else math.nan


def _hann(x):
    """Original whole-window symmetric Hann periodogram, cycles per tick."""
    w = np.hanning(len(x))
    p = np.abs(np.fft.rfft(w * (x - np.mean(x)))) ** 2 / np.sum(w ** 2)
    f = np.fft.rfftfreq(len(x))
    use = (f >= .002) & (f <= .1) & (p > 0)
    if use.sum() < 10:
        return None
    return -float(np.polyfit(np.log10(f[use]), np.log10(p[use]), 1)[0])


def _welch_rows(a, segment=1024):
    """Vectorized Welch log-log regressions for control and moving windows."""
    f, p = welch(a, fs=1., nperseg=min(segment, a.shape[1]), window="hann")
    band = (f >= .005) & (f <= .15)
    p = p[:, band]
    f = np.log(f[band])
    valid = p > 0
    n = valid.sum(axis=1)
    centered = (f - (f * valid).sum(axis=1, keepdims=True) / np.maximum(n[:, None], 1)) * valid
    y = np.log(np.where(valid, p, 1.))
    denom = (centered ** 2).sum(axis=1)
    return np.divide(-(centered * y).sum(axis=1), denom,
                     out=np.full(len(a), np.nan), where=(n >= 3) & (denom > 0) & (np.ptp(a, axis=1) > 0))


def _median_tail(values):
    if not len(values):
        return None, None, 0
    xmin = float(np.median(values))
    tail = values[values >= xmin]
    with np.errstate(over="ignore", invalid="ignore"):
        denom = np.log(tail / xmin).sum()
    alpha = float(1 + len(tail) / denom) if np.isfinite(denom) and denom > 0 else None
    return alpha, xmin, len(tail)


def _events(x):
    q = float(np.quantile(x, .75))
    start, end, size = avalanche_runs(x, q)
    return q, end - start, size


def _iid_range(x, first, observed, seed):
    """Use the archived two independent seed streams for equal 900-tick comparisons."""
    rng = np.random.default_rng(71041 + seed)
    b = [first]
    for k in range(0, 499, 64):
        draws = np.stack([rng.permutation(x) for _ in range(min(64, 499-k))])
        b.extend(_welch_rows(draws))
    b = np.array(b, dtype=float)
    b = b[np.isfinite(b)]
    if not len(b):
        return None, None, 0, None
    lo, hi = np.quantile(b, [.025, .975])
    return float(lo), float(hi), len(b), int(np.count_nonzero(b >= observed))


def _window(signal, label, start, x, seed):
    q, dur, size = _events(x)
    n = len(x)
    welch_result = spectrum(x)
    beta = welch_result["psd_beta"]
    beta256 = _welch_rows(x[None, :], 256)[0]
    alpha_s, xmin_s, n_s = _median_tail(size)
    alpha_t, xmin_t, n_t = _median_tail(dur)
    row = dict(signal=signal, window=label, start_tick=start, end_tick=start+n-1, length=n,
               mean=float(x.mean()), sd=float(x.std()), lag_one=None, threshold=q,
               events=len(size), longest=int(dur.max(initial=0)),
               left_censored=bool(x[0]>q), right_censored=bool(x[-1]>q),
               duration_ge3=int((dur>=3).sum()), beta_Hann=_hann(x), beta=beta,
               beta256=float(beta256) if np.isfinite(beta256) else None,
               welch_segments=1+(n-min(1024,n))//512,
               alpha_Hann_pack=alpha_s, xmin_Hann_pack=xmin_s, n_S_Hann_pack=n_s,
               duration_alpha_Hann_pack=alpha_t, duration_xmin_Hann_pack=xmin_t, n_T_Hann_pack=n_t,
               size_alpha=None, size_xmin=None, n_S=None, duration_alpha=None, duration_xmin=None,
               n_T=None, beta_iid=None, iid_events=None, iid_longest=None, beta_block32=None,
               beta_iaaft=None, iaaft_longest=None, beta_iid_p025=None, beta_iid_p975=None,
               iid_draws=0, iid_at_least_original=None)
    if np.std(x[1:]) > 0 and np.std(x[:-1]) > 0:
        lag = np.corrcoef(x[1:], x[:-1])[0, 1]
        row["lag_one"] = float(lag) if np.isfinite(lag) else None
    if len(size) <= _MAX_EVENTS:
        for name, data, floor, support in (("size",size,0.,"n_S"), ("duration",dur,3.,"n_T")):
            fit = tail_fit(data, min_xmin=floor, min_tail=50, candidate_limit=None)
            row[name+"_alpha"] = fit["alpha"]
            row[name+"_xmin"] = fit["xmin"]
            row[support] = fit["n_tail"]
    if beta is not None and n <= _MAX_CONTROL:
        rng = np.random.default_rng(seed)
        iid = rng.permutation(x)
        _, iid_dur, _ = _events(iid)
        m = n//32*32
        blocks = x[:m].reshape(-1,32)
        block = np.r_[blocks[rng.permutation(len(blocks))].ravel(), x[m:]]
        surrogate = iaaft(x, rng=rng, iterations=100)
        row.update(beta_iid=spectrum(iid)["psd_beta"], iid_events=len(iid_dur),
                   iid_longest=int(iid_dur.max(initial=0)), beta_block32=spectrum(block)["psd_beta"],
                   beta_iaaft=spectrum(surrogate)["psd_beta"],
                   iaaft_longest=int(_events(surrogate)[1].max(initial=0)))
        if n == _WIDTH:
            lo, hi, count, ge = _iid_range(x, row["beta_iid"], beta, seed)
            row.update(beta_iid_p025=lo, beta_iid_p975=hi, iid_draws=count, iid_at_least_original=ge)
    return row


def _scan(x, start, limit):
    """Recompute each within-window threshold. Gaps have already split the input."""
    windows = np.lib.stride_tricks.sliding_window_view(x, _WIDTH)
    positions = np.linspace(0, len(windows)-1, min(len(windows),limit), dtype=int)
    counts, longest, slopes, lasting = [], [], [], []
    for i in range(0,len(positions),64):
        batch = windows[positions[i:i+64]]
        slopes.extend(_welch_rows(batch))
        above = batch > np.quantile(batch, .75, axis=1, keepdims=True)
        # False columns at both ends keep edge-censored events inside each row.
        changes = np.diff(np.pad(above.astype(np.int8), ((0,0),(1,1))), axis=1)
        rows, a = np.where(changes == 1)
        _, b = np.where(changes == -1)
        duration = b-a
        mx = np.zeros(len(batch),int)
        np.maximum.at(mx, rows, duration)
        longest.extend(mx)
        counts.extend(np.count_nonzero(changes==1,axis=1))
        lasting.extend(np.bincount(rows[duration>=3], minlength=len(batch)))
    slopes = np.asarray(slopes)
    valid = slopes[np.isfinite(slopes)]
    bq = np.quantile(valid, _Q) if len(valid) else [None]*len(_Q)
    quantiles = np.quantile(np.array([counts,longest,lasting]), _Q, axis=1)
    for q, b, (c,d,l) in zip(_Q,bq,quantiles):
        yield dict(signal="firing_var",start_tick=start,end_tick=start+len(x)-1,
                   length=_WIDTH,possible=len(windows),samples=len(positions),valid_beta=len(valid),
                   quantile=q,events=float(c),longest=float(d),duration_ge3=float(l),
                   beta=float(b) if b is not None else None)


def analyze(rows, *, seed=0):
    """Analyze ordered numeric tick records. Never pool across gaps or channels."""
    if isinstance(seed,bool) or not isinstance(seed, Integral) or seed<0:
        raise ValueError("Use a nonnegative integer seed")
    ticks = [r.get("tick") for r in rows]
    if any(not isinstance(t,Integral) or isinstance(t,bool) for t in ticks):
        raise ValueError("Expected integer ticks")
    ticks = [int(t) for t in ticks]
    if any(b<=a for a,b in zip(ticks,ticks[1:])):
        raise ValueError("Ticks must increase strictly")
    adjacent = np.array([b==a+1 for a,b in zip(ticks,ticks[1:])],dtype=bool)
    windows, scan, coverage, warnings = [], [], [], []
    for signal in _SIGNALS:
        if not any(signal in row for row in rows):
            continue
        x = np.array([_number(row.get(signal)) for row in rows])
        valid = np.isfinite(x)
        link = adjacent & valid[1:] & valid[:-1]
        starts = np.flatnonzero(valid & ~np.r_[False,link])
        stops = np.flatnonzero(valid & ~np.r_[link,False]) + 1
        eligible = [(int(a),int(b)) for a,b in zip(starts,stops)
                    if b-a>=_MIN and np.ptp(x[a:b])>0]
        chosen = sorted(sorted(eligible, key=lambda ab: ab[0]-ab[1])[:_MAX_SEGMENTS])
        used = sum(b-a for a,b in chosen)
        coverage.append(dict(signal=signal, finite=int(valid.sum()), segments=len(starts),
                             eligible=len(eligible), selected=len(chosen), used=used, omitted=len(x)-used))
        if not used:
            warnings.append(f"{signal} has no varying segment of at least {_MIN} contiguous finite ticks.")
            continue
        if len(starts)>1 or used < len(x):
            warnings.append(f"{signal} has separate segments or excluded samples. See coverage and tick ranges.")
        long = sum(b-a>=2*_WIDTH for a,b in chosen)
        for a,b in chosen:
            def add(lo, hi, label):
                if np.ptp(x[lo:hi])==0:
                    warnings.append(f"{signal} has a constant {label} at tick {ticks[lo]}. Comparison omitted.")
                    return
                windows.append(_window(signal, label, ticks[lo], x[lo:hi], int(seed)))
            add(a,b,"full")
            if b-a>_WIDTH:
                add(b-_WIDTH,b,"trailing_900")
            if signal=="firing_var" and b-a>=2*_WIDTH:
                grid = (b-a)//_WIDTH
                limit = _MAX_BLOCKS//long
                for k in np.linspace(0,grid-1,min(grid,limit),dtype=int):
                    lo = a+int(k)*_WIDTH
                    add(lo,lo+_WIDTH,"block_900")
                if grid>limit:
                    warnings.append(f"Disjoint block rows sampled at {limit} of {grid} positions starting at tick {ticks[a]}.")
                scan.extend(_scan(x[a:b], ticks[a], _SCAN_LIMIT//long))
    if not windows:
        warnings.append("Scaling needs a varying firing_var, pulse_spikes or active_edges channel.")
    if any(r["beta"] is None or r["beta_Hann"] is None for r in windows):
        warnings.append("A spectral slope lacked enough positive bins. See the method-specific support rules.")
    if any(r["events"]>_MAX_EVENTS for r in windows):
        warnings.append(f"Exact tail search skipped above {_MAX_EVENTS} events. Median-cutoff counts remain available.")
    if any(r["size_alpha"] is None or r["duration_alpha"] is None for r in windows):
        warnings.append("A missing tail estimate indicates fewer than 50 supported events, a degenerate fit or the search budget. The median estimates use their displayed counts.")
    if any(r["length"]>_MAX_CONTROL for r in windows):
        warnings.append(f"Surrogates skipped for windows longer than {_MAX_CONTROL} ticks.")
    if scan:
        warnings.append("The sliding windows overlap. Their marginal quantiles describe placement sensitivity.")
        if any(r["samples"]<r["possible"] for r in scan):
            warnings.append("The rolling scan used evenly spaced starts. See samples and possible.")
        if any(r["valid_beta"]<r["samples"] for r in scan):
            warnings.append("Undefined rolling slopes were omitted from beta quantiles. Event statistics retain every selected start.")
    return dict(metrics=dict(rows=len(rows), signals=len(coverage), windows=len(windows),
                             tick_gaps=int(np.count_nonzero(~adjacent)), comparison_ticks=_WIDTH,
                             quantile=.75, minimum_tail=50, surrogate_seed=int(seed),
                             rolling_windows=sum(r["samples"] for r in scan if r["quantile"]==0)),
                tables=dict(windows=windows,scan=scan,coverage=coverage), warnings=warnings)
