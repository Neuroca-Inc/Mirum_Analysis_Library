"""Endogenous-tick instruments operating on one finite contiguous 1-D segment.

Source conventions, departures and parameter choices are in docs/dynamics.md.
No runtime state, filesystem operations or global random generator are used.
"""
from __future__ import annotations

import math

import numpy as np
from scipy.signal import welch


def _vector(x):
    x = np.asarray(x, dtype=float)
    if x.ndim != 1 or not np.isfinite(x).all():
        raise ValueError("expected one finite contiguous signal")
    return x


def permutation_entropy(x, *, order=5, delay=1):
    """Normalized Bandt–Pompe entropy. Equal amplitudes retain temporal order."""
    if order not in range(2, 11) or delay < 1:
        raise ValueError("order must be 2..10 and delay must be positive")
    x = _vector(x)
    length = 1 + (order - 1) * delay
    if len(x) <= length:
        return None
    patterns = np.lib.stride_tricks.sliding_window_view(x, length)[:, ::delay]
    ordering = np.argsort(patterns, kind="stable", axis=1)
    # Base-m identifiers fit in int64 for m <= 10. Avoid sorting a record array.
    ids = ordering @ (order ** np.arange(order))
    _, counts = np.unique(ids, return_counts=True)
    probs = counts / counts.sum()
    return float(-(probs @ np.log(probs)) / math.lgamma(order + 1))


def lz76_count(bits):
    """Exhaustive binary LZ76 parse with an overlapping history and terminal phrase."""
    values = _vector(bits)
    if not np.isin(values, [0, 1]).all():
        raise ValueError("LZ76 expects binary symbols")
    data = values.astype(np.uint8).tobytes()
    start, phrases, n = 0, 0, len(data)
    while start < n:
        # Probe for a previous occurrence beginning strictly before this phrase.
        # The match may extend past its beginning, as in the dashboard parser.
        limit = n - start
        lo, hi = 0, 1
        while hi <= limit and data.find(data[start:start+hi], 0, start+hi-1) >= 0:
            lo, hi = hi, hi * 2
        hi = min(limit + 1, hi)
        while hi - lo > 1:
            mid = (lo + hi) // 2
            if data.find(data[start:start+mid], 0, start+mid-1) >= 0:
                lo = mid
            else:
                hi = mid
        start += hi
        phrases += 1
    return phrases


def lz_norm(bits):
    """Dashboard c(n) log2(n)/n. The finite-length statistic can exceed one."""
    n = len(bits)
    return lz76_count(bits) * math.log2(n) / n if n > 1 else 0.0


def dfa_alpha(x):
    """First-order detrended fluctuation slope at the dashboard's log scales."""
    x = _vector(x)
    if len(x) < 128 or np.ptp(x) == 0:
        return None
    integrated = np.cumsum(x - x.mean())
    scales = np.unique(np.rint(np.geomspace(7, min(2048, len(x)//4), 17)).astype(int))
    points = []
    for size in scales:
        n = len(x) // size
        blocks = integrated[:n*size].reshape(n, size)
        t = np.arange(size) - (size - 1) / 2
        slopes = (blocks @ t) / (t @ t)
        residuals = blocks - (blocks.mean(axis=1, keepdims=True) + slopes[:, None] * t)
        rms = np.sqrt(np.mean(residuals**2))
        if rms > 0:
            points.append((size, rms))
    if len(points) < 5:
        return None
    scales, fluctuation = np.log(np.asarray(points)).T
    return float(np.polyfit(scales, fluctuation, 1)[0])


def spectrum(x):
    """Welch positive-frequency peak and entropy, plus the Mirum probe band fit."""
    x = _vector(x)
    result = dict(peak_cycles_per_tick=None, peak_period_ticks=None, peak_fraction=None,
                  spectral_entropy=None, psd_beta=None, fit_bins=0, welch_segment_ticks=None)
    if len(x) < 16 or np.ptp(x) == 0:
        return result
    n = min(1024, len(x))
    f, p = welch(x, fs=1.0, window="hann", nperseg=n, detrend="constant")
    f, p = f[1:], p[1:]
    if p.sum() <= 0 or not np.isfinite(p).all():
        return result
    probs = p / p.sum()
    positive = probs[probs > 0]
    peak = np.argmax(p)
    band = (f >= .005) & (f <= .15) & (p > 0)
    count = int(np.count_nonzero(band))
    result.update(peak_cycles_per_tick=float(f[peak]), peak_period_ticks=float(1/f[peak]),
                  peak_fraction=float(probs[peak]), welch_segment_ticks=n,
                  spectral_entropy=float(-(positive @ np.log(positive)) / math.log(len(p))),
                  fit_bins=count)
    if count >= 3 and len(x) >= 128:
        result["psd_beta"] = -float(np.polyfit(np.log(f[band]), np.log(p[band]), 1)[0])
    return result


def avalanche_runs(x, threshold):
    """Half-open start/end indexes and summed excess over each strict exceedance."""
    x = _vector(x)
    if not np.isfinite(threshold):
        raise ValueError("threshold must be finite")
    above = x > threshold
    starts = np.flatnonzero(above & ~np.r_[False, above[:-1]]) if len(x) else np.array([], int)
    ends = np.flatnonzero(above & ~np.r_[above[1:], False]) + 1 if len(x) else np.array([], int)
    sizes = np.add.reduceat(np.where(above, x - threshold, 0.0), starts)
    return starts, ends, sizes


def tail_fit(values, *, min_tail=50, min_xmin=0., candidate_limit=128):
    """Mirum's continuous-tail estimate with a bounded search over cutoffs.

    The discrepancy follows the original right-step empirical CDF convention.
    Set candidate_limit=None to examine every eligible distinct cutoff.
    """
    if min_tail < 2 or (candidate_limit is not None and candidate_limit < 1):
        raise ValueError("invalid tail search limits")
    x = np.sort(_vector(values))
    x = x[x > 0]
    idx = np.flatnonzero(np.r_[True, np.diff(x) != 0]) if len(x) else np.array([], int)
    idx = idx[(x[idx] >= min_xmin) & (len(x) - idx >= min_tail)]
    total = len(idx)
    if candidate_limit and total > candidate_limit:
        idx = idx[np.linspace(0, total-1, candidate_limit, dtype=int)]
    best = dict(alpha=None, xmin=None, n_tail=0, ks=None, candidates=int(len(idx)),
                eligible=int(total))
    for i in idx:
        tail = x[i:]
        n = len(tail)
        xmin = tail[0]
        if tail[-1] == xmin:
            continue
        logs = np.log(tail) - math.log(xmin)
        denom = float(logs.sum())
        if denom <= 0:
            continue
        exponent = n / denom
        distance = float(np.max(np.abs(np.arange(1, n+1)/n + np.expm1(-exponent * logs))))
        if best["ks"] is None or distance < best["ks"]:
            best.update(alpha=1+exponent, xmin=float(xmin), n_tail=n, ks=distance)
    return best


def _episodes(x, *, tails=False):
    q = float(np.quantile(x, .75))
    starts, ends, sizes = avalanche_runs(x, q)
    durations = ends - starts
    out = dict(q75=q, avalanches=len(starts), longest_ticks=int(durations.max(initial=0)),
               largest_excess=float(sizes.max(initial=0)),
               left_censored=bool(x[0] > q), right_censored=bool(x[-1] > q))
    if tails:
        for kind, data, xmin in (("size", sizes, 0.), ("duration", durations, 3.)):
            fit = tail_fit(data, min_xmin=xmin)
            out.update({kind+"_"+key: value for key, value in fit.items()})
    return out


def iaaft(x, *, rng, iterations=100):
    """Iterative amplitude-adjusted Fourier surrogate retaining the exact marginal."""
    x = _vector(x)
    if iterations < 1 or not len(x):
        raise ValueError("IAAFT needs samples and positive iterations")
    amplitudes = np.abs(np.fft.rfft(x))
    ordered = np.sort(x)
    y = rng.permutation(x)
    for _ in range(iterations):
        phase = np.angle(np.fft.rfft(y))
        template = np.fft.irfft(amplitudes * np.exp(1j*phase), n=len(x))
        y[np.argsort(template, kind="stable")] = ordered
    return y


def surrogate_controls(x, *, seed=0, replicates=1, iterations=100):
    """Compare one segment with iid, 32-tick block and IAAFT surrogates.

    Returns rows for a descriptive comparison. One realization cannot give a
    significance level. The spectral error measures surrogate fidelity.
    """
    x = _vector(x)
    if len(x) < 128 or np.ptp(x) == 0 or replicates < 1:
        raise ValueError("controls need >=128 varying samples and positive replicates")
    rng = np.random.default_rng(seed)
    target = np.abs(np.fft.rfft(x - x.mean()))
    denom = np.linalg.norm(target)

    def record(kind, trial, s):
        error = np.linalg.norm(np.abs(np.fft.rfft(s - s.mean())) - target)
        return dict(kind=kind, trial=trial, n=len(s),
                    relative_fft_error=float(error / denom) if denom > 0 else None,
                    perm_entropy_norm=permutation_entropy(s),
                    **spectrum(s), **_episodes(s))

    out = [record("observed", 0, x)]
    n = len(x)//32*32
    blocks = x[:n].reshape(-1, 32)
    for trial in range(1, replicates+1):
        out.append(record("iid", trial, rng.permutation(x)))
        y = np.r_[blocks[rng.permutation(len(blocks))].ravel(), x[n:]]
        out.append(record("block32", trial, y))
        out.append(record("iaaft", trial, iaaft(x, rng=rng, iterations=iterations)))
    return out
