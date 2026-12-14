"""Compare matched harmonic fits on recorded ticks and wall-clock times."""
from __future__ import annotations

import hashlib
import math
from numbers import Integral

import numpy as np


_CLOCKS = ("wall_time_s", "ts", "run_elapsed_s", "wall_elapsed_s", "elapsed_s",
           "wall_s", "timestamp", "wall_ts", "ts_epoch", "exo_time_s", "seconds")
_DEFAULT = ("sie_v2_valence_01", "sie2_valence_01", "sie_v2", "v2", "evt_sie_v2_valence_01",
            "sie_gate", "pulse_spikes", "sie_runtime_valence_01", "sie_v2_reward_mean",
            "connectome_entropy", "active_synapses", "firing_var", "b1_z", "vt_entropy",
            "td_signal", "signal")
_MIN = 32
_CAP = 384
_NULL = 39


def _column(rows, key):
    def number(row):
        try:
            x = float(row[key])
            return x if abs(x) < 1e120 else math.nan
        except (KeyError, TypeError, ValueError, OverflowError):
            return math.nan
    return np.fromiter(map(number, rows), dtype=float, count=len(rows))


def _basis(x, cycles):
    """Orthonormal sine and cosine design with the intercept projected out."""
    phase = (cycles[:, None] * (2 * math.pi)) * (x / x[-1])
    s, c = np.sin(phase), np.cos(phase)
    s -= s.mean(axis=1, keepdims=True)
    c -= c.mean(axis=1, keepdims=True)
    s /= np.maximum(np.linalg.norm(s, axis=1, keepdims=True), 1e-13)
    c -= np.einsum("ij,ij->i", s, c)[:, None] * s
    c /= np.maximum(np.linalg.norm(c, axis=1, keepdims=True), 1e-13)
    return s, c


def _scores(design, signals):
    a, b = design
    # Each row of signals has unit norm after centering.
    return np.clip(np.einsum("ij,kj->ki", a, signals)**2 +
                   np.einsum("ij,kj->ki", b, signals)**2, 0., 1.)


def _peaks(y):
    # Same five-tick neighborhood and height-first exclusion as the VDM scanner.
    candidates = np.flatnonzero((y[1:-1] >= y[:-2]) & (y[1:-1] > y[2:])) + 1
    kept = []
    threshold = .25 * y.std()
    for i in sorted(candidates, key=lambda j: -y[j]):
        base = max(y[max(0, i-5):i+1].min(), y[i:i+6].min())
        if y[i]-base >= threshold and all(abs(j-i) >= 5 for j in kept):
            kept.append(i)
    return np.array(sorted(kept), dtype=int)


def _p(null, observed):
    return float((1 + np.count_nonzero(null >= observed - 1e-12)) / (1 + len(null)))


def _fit(clock, y, cycles, index, peaks):
    period = float(clock[-1]/cycles[index])
    angles = (2*math.pi/period)*clock
    design = np.column_stack((np.ones(len(y)), np.sin(angles), np.cos(angles)))
    offset, a, b = np.linalg.lstsq(design, y, rcond=None)[0]
    phase = math.atan2(b, a)
    concentration = abs(np.mean(np.exp(1j*(angles[peaks]+phase)))) if len(peaks) >= 2 else None
    return period, math.hypot(a, b), phase, float(concentration) if concentration is not None else None


def _compare(t0, clock, times, data, seed):
    """Share permutation designs between all signals on exactly this window."""
    n = len(times)
    ticks = np.arange(n, dtype=float)
    wall = times - times[0]
    dt = np.diff(wall)
    cv = float(dt.std()/dt.mean())
    # Use the same trial cycle counts on both clocks and in every null.
    lower, upper = max(2., (n-1)/120), (n-1)/5
    cycles = np.linspace(lower, upper, math.ceil((upper-lower)*4)+1)
    names = list(data)
    ys = np.array(list(data.values()))
    centered = ys - ys.mean(axis=1, keepdims=True)
    centered /= np.max(np.abs(centered), axis=1, keepdims=True)
    centered /= np.linalg.norm(centered, axis=1, keepdims=True)
    regular = cv < 1e-6
    tick_basis = _basis(ticks, cycles)
    wall_basis = tick_basis if regular else _basis(wall, cycles)
    t_scores, w_scores = _scores(tick_basis, centered), _scores(wall_basis, centered)
    # Independent streams keep the signal control unchanged on fixed-dt inputs.
    entropy = int.from_bytes(hashlib.sha256(f"{seed}/{t0}/{n}".encode()).digest()[:16], "big")
    rng_dt, rng_y = (np.random.default_rng(s) for s in np.random.SeedSequence(entropy).spawn(2))
    shifted, shuffled = [], []
    dt_max = []
    for _ in range(_NULL):
        if not regular:
            shuffled_time = np.r_[0., np.cumsum(rng_dt.permutation(dt))]
            null = _basis(shuffled_time, cycles)
            dt_max.append(_scores(null, centered).max(axis=1))
        shift = int(rng_y.integers(1, n))
        shifted.append(np.roll(centered, shift, axis=1))
        shuffled.append(centered[:, rng_y.permutation(n)])
    all_nulls = np.concatenate(shifted+shuffled, axis=0)
    t_null = _scores(tick_basis, all_nulls).max(axis=1).reshape(2, _NULL, len(names))
    w_null = _scores(wall_basis, all_nulls).max(axis=1).reshape(2, _NULL, len(names))
    for i, name in enumerate(names):
        ti, wi = int(t_scores[i].argmax()), int(w_scores[i].argmax())
        tr, wr = float(t_scores[i, ti]), float(w_scores[i, wi])
        peaks = _peaks(ys[i])
        tp, ta, tphase, tc = _fit(ticks, ys[i], cycles, ti, peaks)
        wp, wa, wphase, wc = _fit(wall if not regular else ticks*dt.mean(), ys[i], cycles, wi, peaks)
        dt_null = np.array(dt_max)[:,i] if not regular else None
        difference = wr-tr
        yield dict(signal=name, clock=clock, start_tick=t0, end_tick=t0+n-1, n=n,
                   span_s=float(wall[-1]), dt_cv=cv, distinguishable_clock_axes=not regular,
                   trial_frequencies=len(cycles), tick_period=tp, wall_period_s=wp,
                   constant_dt_period_s=tp*float(np.median(dt)), constant_dt_r2=tr,
                   tick_r2=tr, wall_r2=wr, wall_minus_tick_r2=difference,
                   tick_amplitude=ta, wall_amplitude=wa, tick_phase_rad=tphase, wall_phase_rad=wphase,
                   peaks=len(peaks), tick_peak_r=tc, wall_peak_r=wc,
                   dt_shuffle_count=0 if regular else _NULL,
                   dt_shuffle_wall_r2_median=float(np.median(dt_null)) if not regular else None,
                   dt_shuffle_wall_r2_p95=float(np.percentile(dt_null, 95)) if not regular else None,
                   dt_shuffle_wall_p_ge=_p(dt_null,wr) if not regular else None,
                   signal_permutation_tick_p_ge=_p(t_null[1,:,i],tr),
                   signal_permutation_wall_p_ge=_p(w_null[1,:,i],wr),
                   shift_abs_difference_p_ge=_p(abs(w_null[0,:,i]-t_null[0,:,i]),abs(difference))
                   if not regular else None)


def analyze(rows, *, seed=0, signals=None, boundaries=()):
    """Evaluate one to eight signals. Clocks and signal gaps split eligible windows."""
    if not rows:
        raise ValueError("No tick rows supplied")
    if any(isinstance(r.get("tick"),bool) or not isinstance(r.get("tick"), Integral) for r in rows):
        raise ValueError("Expected integer ticks")
    ticks = np.array([r["tick"] for r in rows], dtype=np.int64)
    if np.any(ticks[1:] <= ticks[:-1]):
        raise ValueError("Periodicity needs strictly increasing ticks")
    boundaries = set(boundaries)
    breaks = (np.diff(ticks) != 1) | np.array([t in boundaries for t in ticks[1:]], bool)
    warnings = []
    # Clock selection depends on coverage alone. Do not splice time fields.
    best = -1
    clock = times = None
    for key in _CLOCKS:
        if not any(key in r for r in rows):
            continue
        x = _column(rows,key)
        valid = np.isfinite(x)
        usable = int(np.count_nonzero(valid[1:] & valid[:-1] & (np.diff(x)>0) & ~breaks))
        if usable > best:
            clock, times, best = key, x, usable
    metrics = dict(clock=clock, rows=len(rows), valid_intervals=max(0,best), windows=0,
                   signals_tested=0, null_draws_per_control=_NULL, max_window_ticks=_CAP)
    if best <= 0 or times is None:
        return dict(metrics=metrics,tables={},warnings=["No adjacent measured wall times. Tick spectra remain separate."])
    if signals is None:
        names=[]
        for key in _DEFAULT:
            v = _column(rows, key)
            finite = v[np.isfinite(v)]
            if len(finite)>=_MIN and np.ptp(finite)>0:
                names.append(key)
            if len(names)==3:
                break
    else:
        names=list(dict.fromkeys([signals] if isinstance(signals,str) else signals))
        if len(names)>8:
            raise ValueError("Select up to eight signals per clock comparison")
        if set(names) & (set(_CLOCKS)|{"t","tick","endo_tick","step","tick_idx"}):
            raise ValueError("Select a signal independent of clock coordinates")
    if best < len(rows)-1:
        warnings.append("Time resets, absent times, tick gaps and session boundaries split the fits.")
    groups = {}
    coverage = []
    for name in names:
        y = _column(rows,name)
        valid = np.isfinite(y) & np.isfinite(times)
        links = valid[1:] & valid[:-1] & ~breaks & (np.diff(times)>0)
        starts = np.flatnonzero(valid & ~np.r_[False, links])
        stops = np.flatnonzero(valid & ~np.r_[links, False])+1
        runs = [(int(a),int(b)) for a,b in zip(starts,stops) if b-a>=_MIN]
        windows = []
        for a,b in runs:
            chunks = math.ceil((b-a)/_CAP)
            points = [a + ((b-a)*k)//chunks for k in range(chunks+1)]
            windows.extend((lo,hi) for lo,hi in zip(points,points[1:]) if np.ptp(y[lo:hi])>0)
        if len(windows)>4:
            windows = [windows[i] for i in np.rint(np.linspace(0,len(windows)-1,4)).astype(int)]
        used = 0
        for a,b in windows:
            groups.setdefault((a,b),{})[name] = y[a:b]
            used += b-a
        coverage.append(dict(signal=name, finite_pairs=int(valid.sum()), contiguous_runs=len(starts),
                             runs_at_least_32=len(runs), rows_used=used, omitted=len(rows)-used))
        if used==0:
            warnings.append(f"{name} has no eligible nonconstant window with 32 adjacent measurements.")
        elif used<len(rows):
            warnings.append(f"{name} fits cover {used} of {len(rows)} rows. See the exact tick ranges.")
    tests = []
    for (a,b), data in sorted(groups.items()):
        tests.extend(_compare(int(ticks[a]), clock, times[a:b], data, seed))
    if not tests:
        warnings.append("Specify a varying numeric signal with adequate clock coverage.")
    if any(not test["distinguishable_clock_axes"] for test in tests):
        warnings.append("Near-uniform spacing makes normalized clocks equivalent. Interval permutations skipped there.")
    if tests:
        warnings.append("Exploratory harmonic fits. Permutation ranks are window-specific and cannot identify a causal clock.")
    metrics.update(windows=len(groups), signals_tested=len({row["signal"] for row in tests}))
    tables = {"comparison":tests, "coverage":coverage}
    return dict(metrics=metrics, tables={k:v for k,v in tables.items() if v}, warnings=warnings)


def check_period(rows, signal, period, *, clock, fit_rows=None, boundaries=()):
    """Re-evaluate one prespecified period on one continuous session.

    Use clock="tick" for a period in ticks or the name of a wall column for
    a period in seconds. Supply fit_rows to score the untouched suffix with
    the prefix coefficients. The reported phase is relative to the first row.
    """
    if clock not in (*_CLOCKS, "tick") or signal == clock:
        raise ValueError("Select tick or a wall-clock field and a separate signal")
    if not math.isfinite(period) or period <= 0:
        raise ValueError("Period must be finite and positive")
    n = len(rows)
    k = n if fit_rows is None else fit_rows
    if isinstance(k, bool) or not isinstance(k, Integral) or not 4 <= k <= n or n-k == 1:
        raise ValueError("Fit at least four rows and leave zero or at least two test rows")
    boundaries = set(boundaries)
    for i,r in enumerate(rows):
        t = r.get("tick")
        if (not isinstance(t, Integral) or isinstance(t, bool) or
                (i and (t in boundaries or t != rows[i-1]["tick"]+1))):
            raise ValueError("Choose one uninterrupted sequence of integer ticks")
    x, y = _column(rows,clock), _column(rows,signal)
    if not (np.isfinite(x).all() and np.isfinite(y).all() and np.all(np.diff(x)>0)):
        raise ValueError("Check period needs complete signals and a strictly increasing clock")
    if np.ptp(y[:k])==0:
        raise ValueError("A constant signal has no defined fit score")
    with np.errstate(over="ignore", invalid="ignore"):
        angles = 2*math.pi*((x-x[0])/period)
    if not np.isfinite(angles).all():
        raise ValueError("Period too small to resolve")
    design = np.column_stack((np.ones(n), np.sin(angles), np.cos(angles)))
    beta, _, rank, _ = np.linalg.lstsq(design[:k],y[:k],rcond=None)
    if rank<3:
        raise ValueError("Period is degenerate at these samples")
    prediction = design @ beta

    def score(s):
        z = y[s]
        if len(z) < 2 or np.ptp(z) == 0:
            return None
        return float(1.-np.sum((z-prediction[s])**2)/np.sum((z-z.mean())**2))

    return dict(signal=signal, clock=clock, period=float(period), start_tick=int(rows[0]["tick"]),
                end_tick=int(rows[-1]["tick"]), fit_rows=int(k), evaluation_rows=int(n-k),
                offset=float(beta[0]), amplitude=math.hypot(beta[1],beta[2]),
                phase_rad=math.atan2(beta[2],beta[1]), fit_r2=score(slice(0,k)),
                evaluation_r2=score(slice(k,n)))
