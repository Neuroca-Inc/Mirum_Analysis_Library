"""Read-only Mirum and legacy VDM scalar dynamics on an endogenous tick axis."""
from __future__ import annotations

import math
from functools import lru_cache
from numbers import Integral

import numpy as np

from .dynamics_core import (_episodes, avalanche_runs, dfa_alpha, lz_norm,
                            permutation_entropy, spectrum, surrogate_controls)
from .dynamics_state import correlation_dimension, event_complexity, recurrence, structural_basins

# Never merge fields. The order only selects a bounded automatic panel.
_PRIORITY = (
    "firing_var", "firing_variance", "pulse_spikes", "connectome_entropy", "entropy", "conn_entropy",
    "complexity_cycles", "complexity", "cycle_count", "vt_entropy", "sie_gate", "gate",
    "sie_v2_reward_mean", "reward_mean", "sie_v2_valence_01", "valence_01",
    "td_signal", "sie_td_error", "td_error", "sie_total_reward", "sie_novelty", "novelty",
    "vt_unique", "void_unique", "vt_coverage", "coverage", "active_edges", "edges_active",
    "nnz", "gini_out", "active_synapses", "gate_pressure", "evt_heat_max",
    "bursts", "waiting", "active", "firing", "omega_mean", "vt_visits", "void_visits",
)
_METADATA = frozenset(("tick", "t", "endo_tick", "step", "tick_idx", "update_index", "ts",
                       "timestamp", "timestamp_utc", "time", "wall_time", "wall_time_s",
                       "run_elapsed_s", "exo_time_s", "phase", "regime",
                       "epoch", "arm", "seed", "id", "node_id", "run_id", "replicate",
                       "macrostate", "microstate", "trial", "index", "rep", "condition"))


def _number(v):
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        return math.nan
    return x if math.isfinite(x) and (x == 0 or 1e-120 <= abs(x) <= 1e120) else math.nan


def _segments(x, ticks):
    good = np.isfinite(x)
    adjacent = good[1:] & good[:-1] & (np.diff(ticks) == 1)
    starts = np.flatnonzero(good & ~np.r_[False, adjacent])
    stops = np.flatnonzero(good & ~np.r_[adjacent, False]) + 1
    return [(int(i), int(j)) for i, j in zip(starts, stops)]


def _windows(x, ticks, name):
    width, stride = 512, 64
    offsets = np.arange(0, len(x)-width+1, stride)
    if len(offsets) > 64:
        offsets = offsets[np.linspace(0, len(offsets)-1, 64, dtype=int)]
    if not len(offsets):
        return []
    lo, hi = float(x.min()), float(x.max())
    bins = np.minimum(15, np.floor(16*((x-lo)/(hi-lo))).astype(int))
    out = []
    for i in offsets:
        w = x[i:i+width]
        p = spectrum(w)
        distance = None
        if i >= width:
            a = np.bincount(bins[i-width:i], minlength=16)/width
            b = np.bincount(bins[i:i+width], minlength=16)/width
            distance = float(np.linalg.norm(np.sqrt(a)-np.sqrt(b))/math.sqrt(2))
        out.append(dict(signal=name, start_tick=int(ticks[i]), end_tick=int(ticks[i+width-1]),
                        mean=float(w.mean()), std=float(w.std()),
                        perm_entropy_norm=permutation_entropy(w),
                        lz_z0_norm=lz_norm(w > w.mean()),
                        peak_period_ticks=p["peak_period_ticks"],
                        spectral_entropy=p["spectral_entropy"],
                        hellinger_previous_512=distance))
    return out


def _signal(name, values, ticks, seed, tables, warnings):
    segments = _segments(values, ticks)
    runs = len(segments)
    i, j = max(segments, key=lambda ab: ab[1]-ab[0], default=(0, 0))
    # Preserve separate spectral summaries for gapped runs where possible.
    eligible = [(a, b) for a, b in segments if b-a >= 16]
    if len(eligible) > 64:
        eligible = sorted(sorted(eligible, key=lambda pair: pair[0]-pair[1])[:64])
        warnings.append(f"{name} reports the 64 longest segment spectra.")
    if runs > 1:
        for a, b in eligible:
            seg = values[a:b]
            tables["segments"].append(dict(signal=name, n=b-a, start_tick=int(ticks[a]),
                                           end_tick=int(ticks[b-1]), mean=float(seg.mean()),
                                           std=float(seg.std()), **spectrum(seg)))
    x, ts = values[i:j], ticks[i:j]
    n = len(x)
    usable = int(np.isfinite(values).sum())
    summary = dict(signal=name, finite=usable, runs=runs, n=n,
                   start_tick=int(ts[0]) if n else None, end_tick=int(ts[-1]) if n else None,
                   omitted=len(values)-n,
                   mean=float(x.mean()) if n else None, std=float(x.std()) if n else None,
                   minimum=float(x.min()) if n else None, maximum=float(x.max()) if n else None)
    if n != len(values):
        warnings.append(f"{name} uses {n} of {len(values)} ticks in the earliest longest "
                        f"complete run ({runs} runs). No gaps filled.")
    if not n or n < 2 or np.ptp(x) == 0:
        summary["status"] = "constant" if n >= 2 else "insufficient"
        return summary

    summary["status"] = "ok" if n >= 128 else "short"
    centered = x - x.mean()
    denom = float(centered @ centered)
    summary.update(lag1=float((centered[:-1] @ centered[1:])/denom) if denom else None,
                   dfa_alpha=dfa_alpha(x), perm_entropy_norm=permutation_entropy(x),
                   **spectrum(x), **_episodes(x, tails=True))
    # Most recent tied exceedances never displace an earlier equally large one.
    starts, ends, sizes = avalanche_runs(x, summary["q75"])
    for rank, k in enumerate(np.argsort(-sizes, kind="stable")[:10], start=1):
        a, b = starts[k], ends[k]
        tables["avalanches"].append(dict(signal=name, rank=rank, start_tick=int(ts[a]),
                                          end_tick=int(ts[b-1]), duration=int(b-a),
                                          excess=float(sizes[k]), censored=bool(a == 0 or b == n)))

    for scale in range(1, 31):
        count = n // scale
        if count < 30:
            break
        coarse = x[:count*scale].reshape(count, scale).mean(axis=1)
        tables["multiscale"].append(dict(signal=name, scale_ticks=scale, n=count,
                                         perm_entropy_norm=permutation_entropy(coarse)))
    tables["windows"].extend(_windows(x, ts, name))
    control = x[:4096]
    summary["control_n"] = 0
    if len(control) >= 128 and np.ptp(control) > 0:
        summary["control_n"] = len(control)
        for row in surrogate_controls(control, seed=seed):
            tables["controls"].append(dict(signal=name, start_tick=int(ts[0]),
                                           end_tick=int(ts[len(control)-1]), **row))
    elif n >= 128:
        warnings.append(f"{name} has a constant control prefix. Select a later window.")
    return summary


def analyze_signals(rows, signals=None, *, seed=0, max_ticks=32768, max_channels=8):
    """Analyze selected exact signal names, or use the bounded automatic panel.

    Call with one ordered run per invocation. Missing or nonfinite observations
    split the stream. This method never replaces, interpolates or sorts records.
    Set max_ticks=None to inspect a complete long run. Explicit channel selection
    overrides max_channels and scopes structural/ePCI fields to those supplied.
    """
    if not isinstance(seed, Integral) or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if max_ticks is not None and (not isinstance(max_ticks, Integral) or max_ticks < 1):
        raise ValueError("max_ticks must be positive or None")
    if not isinstance(max_channels, Integral) or max_channels < 1:
        raise ValueError("max_channels must be positive")
    metrics = {"rows": len(rows), "seed": int(seed), "channels": 0}
    warnings = []
    tables = {k: [] for k in ("signals", "windows", "multiscale", "controls", "avalanches", "segments")}
    result = dict(metrics=metrics, tables=tables, warnings=warnings)
    if not len(rows):
        warnings.append("No ticks supplied.")
        return result
    previous = None
    for row in rows:
        t = row.get("tick")
        if (not isinstance(t, Integral) or isinstance(t, bool) or abs(int(t)) > 2**53-1
                or (previous is not None and t <= previous)):
            raise ValueError("expected strictly increasing integer ticks in one run")
        previous = t
    if max_ticks is not None and len(rows) > max_ticks:
        warnings.append(f"Analyzed first {max_ticks} ticks of {len(rows)}. "
                        "Use analyze_signals(..., max_ticks=None) or select a time span.")
        rows = rows[:max_ticks]
    ticks = np.asarray([r["tick"] for r in rows], dtype=np.int64)
    names = {k for row in rows for k in row if isinstance(k, str)}
    metrics.update(inspected=len(rows), start_tick=int(ticks[0]), end_tick=int(ticks[-1]),
                   tick_gaps=int((np.diff(ticks) != 1).sum()))

    @lru_cache(maxsize=16)
    def column(k):
        return np.fromiter((_number(r.get(k)) for r in rows), float, count=len(rows))

    if signals is not None:
        chosen = [signals] if isinstance(signals, str) else list(signals)
        if not chosen or len(set(chosen)) != len(chosen):
            raise ValueError("specify one or more distinct signal names")
        missing = [k for k in chosen if k not in names or k == "tick"]
        if missing:
            raise ValueError(f"missing signal or tick used as signal: {missing}")
        names = set(chosen)
    else:
        priority = [k for k in _PRIORITY if k in names]
        additional = sorted(k for k in names.difference(priority)
                            if k.lower() not in _METADATA and not k.endswith(("_id", "_hash", "_sha")))
        candidates = priority + additional
        chosen, unchanging = [], []
        for k in candidates:
            x = column(k)
            finite = x[np.isfinite(x)]
            if not len(finite):
                continue
            if len(finite) < 2 or np.ptp(finite) == 0:
                unchanging.append(k)
            else:
                chosen.append(k)
            if len(chosen) >= max_channels:
                break
        chosen.extend(unchanging[:max_channels-len(chosen)])
        metrics["candidate_fields"] = len(candidates)
        if len(chosen) == max_channels and len(candidates) > max_channels:
            warnings.append(f"Automatic panel capped at {max_channels} signals. Use "
                            "analyze_signals(rows, signals=[...]) for exact fields.")
    for name in chosen:
        table = _signal(name, column(name), ticks, int(seed), tables, warnings)
        tables["signals"].append(table)
    metrics["channels"] = len(chosen)
    metrics["control_channels"] = len(tables["controls"])//4
    if not chosen:
        warnings.append("No numeric observations were available for scalar dynamics.")
    epochs = [r.get("epoch", "all") for r in rows] if any("epoch" in r for r in rows) else None
    for stats, extra in (correlation_dimension(names, column, int(seed)),
                         recurrence(ticks, names, column, int(seed), warnings, epochs=epochs),
                         structural_basins(ticks, names, column, warnings),
                         event_complexity(ticks, names, column, int(seed), warnings)):
        metrics.update(stats)
        tables.update(extra)
    return result


def analyze(rows, *, seed=0):
    """Analyze one increasing sequence of numeric records with an integer tick."""
    return analyze_signals(rows, seed=seed)
