"""Read-only, tick-aware information and lag diagnostics for Mirum / VDM.

The estimators, their units, and differences from historical instruments are
documented in docs/flow.md.  No state is written back to a runtime.
"""
from __future__ import annotations

import hashlib
import math
from numbers import Integral

import numpy as np
from scipy.special import fdtrc

# Priority is for automatic selection only. Each channel keeps its producer's name.
_PRIORITY = (
    "connectome_entropy", "entropy", "sie_v2_reward_mean", "reward_mean",
    "vt_coverage", "coverage", "firing_var", "complexity_cycles", "complexity",
    "vt_unique", "void_unique", "sie_gate", "sie_total_reward", "vt_entropy",
    "td_signal", "ute_in_count", "emitted_count", "reconfig_score", "b1_z",
    "active_edges", "edges_active", "gate_pressure", "release_score", "origins",
)
_EXCLUDE = {
    "tick", "t", "endo_tick", "step", "update_index", "tick_idx", "idx",
    "ts", "time", "timestamp", "run_elapsed_s", "wall_time", "dt_wall", "dt", "seed", "run_id",
    "replica_id", "arm", "phase", "epoch", "regime", "microstate", "macrostate",
}


def _integer(value, name, low, high=None):
    if (isinstance(value, bool) or not isinstance(value, Integral) or
            value < low or (high is not None and value > high)):
        raise ValueError(f"Invalid {name}: {value!r}")
    return int(value)


def _number(x):
    try:
        return float(x)
    except (TypeError, ValueError, OverflowError):
        return math.nan


def _symbols(x, bins):
    """Compact ties without discarding rare binary events."""
    distinct = np.unique(x)
    if len(distinct) <= bins:
        return np.searchsorted(distinct, x)
    edges = np.unique(np.quantile(x, np.linspace(0, 1, bins + 1)))
    if len(edges) < 3:
        # Point mass at one extreme. Preserve the other extreme as an event.
        return (x > distinct[0]).astype(np.int64) if np.median(x) == distinct[0] else (
            x >= distinct[-1]).astype(np.int64)
    return np.searchsorted(edges[1:-1], x, side="right")


def _cmi(x, prev, future, bins):
    # Empirical I(source; target_next | target_previous), measured in bits.
    counts = np.bincount((future * bins + prev) * bins + x,
                         minlength=bins ** 3).reshape((bins,) * 3)
    nz = counts.nonzero()
    c = counts[nz].astype(float)
    cb = counts.sum(axis=(0, 2))[nz[1]]
    cab = counts.sum(axis=2)[nz[0], nz[1]]
    cbc = counts.sum(axis=0)[nz[1], nz[2]]
    return max(0.0, float(c @ np.log2((c * cb) / (cab.astype(float) * cbc)) / len(x)))


def transfer_entropy(x, y, *, lag=1, bins=8, state=None, level=None):
    """TE in bits and triple count for one complete, equally spaced sequence.

    lag=1 uses X[t-1] for Y[t] given Y[t-1]. With state and level, all
    three endpoints must match the requested level, as in the VDM macrostate
    instrument. For gapped or missing-valued rows use analyze instead.
    """
    lag = _integer(lag, "lag", 1)
    bins = _integer(bins, "bins", 2, 32)
    x, y = (np.asarray(v, dtype=float) for v in (x, y))
    if (x.ndim != 1 or x.shape != y.shape or len(x) <= lag or
            not (np.isfinite(x).all() and np.isfinite(y).all())):
        raise ValueError("Expected equal, finite vectors longer than the requested lag")
    if (state is None) != (level is None):
        raise ValueError("Provide both state and level")
    dest = np.arange(lag, len(x))
    if state is not None:
        if np.shape(state) != x.shape:
            raise ValueError("State vector must match the two channels")
        ok = np.asarray(state) == level
        dest = dest[ok[dest] & ok[dest - 1] & ok[dest - lag]]
    if len(dest) == 0:
        return {"te_bits": None, "n_pairs": 0}
    a, b = _symbols(x, bins), _symbols(y, bins)
    return {"te_bits": _cmi(a[dest - lag], b[dest - 1], b[dest], bins),
            "n_pairs": len(dest)}


def gaussian_information(values):
    """Gaussian TC, dual TC and O-information in bits on complete rows.

    Raises ValueError on an undefined or ill-conditioned correlation matrix.
    """
    x = np.asarray(values, dtype=float)
    if x.ndim != 2 or x.shape[1] < 2 or len(x) <= x.shape[1] or not np.isfinite(x).all():
        raise ValueError("Expected a complete finite matrix with more rows than channels")
    scale = np.max(np.abs(x), axis=0)
    if (scale == 0).any():
        raise ValueError("Constant information channel")
    x = x / scale
    x -= x.mean(axis=0)
    norm = np.linalg.norm(x, axis=0)
    if (norm == 0).any():
        raise ValueError("Constant information channel")
    x /= norm
    corr = x.T @ x
    eig = np.linalg.eigvalsh(corr)
    if eig[0] <= 1e-12 * eig[-1]:
        raise ValueError("Singular or ill-conditioned information channels")
    logdet = np.log2(eig).sum()
    # det(C without i) / det(C) = (C^-1)[i, i].
    tc = max(0.0, -float(logdet) / 2)
    dtc = max(0.0, float(logdet + np.log2(np.diag(np.linalg.inv(corr))).sum()) / 2)
    return {"tc_bits": tc, "dtc_bits": dtc, "o_bits": tc - dtc}


def information_windows(values, ticks, *, width=150, stride=10, sample_step=1):
    """Recompute the Aura window diagnostic, retaining explicit exclusions."""
    width = _integer(width, "width", 3)
    stride = _integer(stride, "stride", 1)
    step = _integer(sample_step, "sample_step", 1)
    ticks = list(ticks)
    x = np.asarray(values, dtype=float)
    if x.ndim != 2 or x.shape[1] < 2 or x.shape[0] != len(ticks) or width <= x.shape[1]:
        raise ValueError("Need one row per tick and a window longer than the channel count")
    if any(isinstance(t, bool) or not isinstance(t, Integral) for t in ticks):
        raise ValueError("Use integer ticks")
    delta = [int(b) - int(a) for a, b in zip(ticks, ticks[1:])]
    if any(d <= 0 for d in delta):
        raise ValueError("Duplicate or reversed tick")
    gaps = np.cumsum([0] + [int(d != step) for d in delta])
    for i in range(0, len(ticks) - width + 1, stride):
        j = i + width - 1
        row = dict(start_tick=int(ticks[i]), end_tick=int(ticks[j]),
                   center_tick=int(ticks[i + width // 2]), tc_bits=None,
                   dtc_bits=None, o_bits=None, status="ok")
        window = x[i:j + 1]
        if gaps[i] != gaps[j]:
            row["status"] = "tick_gap"
        elif not np.isfinite(window).all():
            row["status"] = "missing"
        else:
            try:
                row.update(gaussian_information(window))
            except ValueError:
                row["status"] = "constant_or_singular"
        yield row


def _segments(valid, contiguous, min_len):
    # contiguous[i] says i can immediately follow i-1. False at i=0.
    join = valid & contiguous & np.roll(valid, 1)
    starts = np.flatnonzero(valid & ~join)
    stops = np.flatnonzero(valid & ~np.roll(join, -1)) + 1
    return [(int(a), int(b)) for a, b in zip(starts, stops) if b - a >= min_len]


def _linear(x, y, segments):
    """Paired, unrestricted and restricted lag-five linear projections."""
    windows = np.lib.stride_tricks.sliding_window_view
    xw = np.vstack([windows(x[a:b], 6) for a, b in segments])
    yw = np.vstack([windows(y[a:b], 6) for a, b in segments])
    count = len(yw)
    empty = dict(n_lag5=count, delta_r2=None, f_lag5=None, p_f_lag5=None)
    if count < 80:
        return empty
    target = yw[:, -1]
    total = float(np.square(target - target.mean()).sum())
    if total <= 0:
        return empty
    mat = np.column_stack([np.ones(count), yw[:, :-1], xw[:, :-1]])
    # Compare nested residual sums in sample. Never apply fitted coefficients to Mirum.
    ss = []
    for w in (6, 11):
        _, resid, rank, _ = np.linalg.lstsq(mat[:, :w], target, rcond=None)
        if rank < w or not len(resid):
            return empty
        ss.append(float(resid[0]))
    if ss[1] <= total * 1e-14:
        return empty
    gain = max(0.0, ss[0] - ss[1])
    f = gain * (count - 11) / (5 * ss[1])
    return dict(n_lag5=count, delta_r2=gain / total, f_lag5=f,
                p_f_lag5=float(fdtrc(5, count - 11, f)))


def _rotations(x, segments, draws, rng):
    if len(segments) == 1:
        k = min(draws, len(x) - 1)
        # All nonidentity rotations when the complete group fits the budget.
        for offset in rng.choice(len(x) - 1, size=k, replace=False):
            yield np.roll(x, int(offset) + 1)
    else:
        lens = np.array([b - a for a, b in segments], dtype=np.int64)
        starts = np.cumsum(lens) - lens
        segment = np.repeat(np.arange(len(lens)), lens)
        local = np.arange(len(x)) - starts[segment]
        for _ in range(draws):
            shifts = rng.integers(lens)
            yield x[starts[segment] + (local - shifts[segment]) % lens[segment]]


def _direction(source, target, x, y, segments, lags, seed, draws, bins):
    def combine(v):
        return np.concatenate([v[a:b] for a, b in segments])

    sx, sy = combine(x), combine(y)
    count = len(sx)
    if sx.min() == sx.max() or sy.min() == sy.max():
        return None
    # Positive rescaling bounds products without introducing a fixed unit.
    x, y = x / np.max(np.abs(sx)), y / np.max(np.abs(sy))
    sx, sy = combine(x), combine(y)
    bx, by = _symbols(sx, bins), _symbols(sy, bins)
    length = np.array([b - a for a, b in segments])
    start = np.cumsum(length) - length
    age = np.arange(count) - np.repeat(start, length)
    dest = [np.flatnonzero(age >= lag) for lag in lags]
    tasks = [(d - lag, by[d - 1], by[d]) for d, lag in zip(dest, lags)]

    def score(v):
        return [_cmi(v[a], b, c, bins) for a, b, c in tasks]

    key = repr((seed, source, target)).encode()
    rng = np.random.default_rng(int.from_bytes(hashlib.sha256(key).digest()[:8], "little"))
    obs = np.array(score(bx))
    null = np.array([score(v) for v in _rotations(bx, segments, draws, rng)])
    nullmax = null.max(axis=1)
    common = dict(source=source, target=target, n_segments=len(segments),
                  n_samples=count, x_bins=len(np.unique(bx)), y_bins=len(np.unique(by)),
                  rotations=len(null))
    records = []
    for i, (d, lag) in enumerate(zip(dest, lags)):
        left, right = sx[d - lag], sy[d]
        left -= left.mean()
        right -= right.mean()
        norm = math.sqrt(float((left * left).sum()) * float((right * right).sum()))
        r = float((left * right).sum()) / norm if norm > 0 else None
        p_shift = (1 + int((null[:, i] >= obs[i] - 1e-12).sum())) / (1 + len(null))
        p_max = (1 + int((nullmax >= obs[i] - 1e-12).sum())) / (1 + len(null))
        mu = float(null[:, i].mean())
        records.append(dict(**common, lag_samples=lag, n_pairs=len(d), r=r,
                            te_bits=float(obs[i]), null_mean_bits=mu,
                            excess_bits=float(obs[i]) - mu, p_shift=p_shift, p_maxlag=p_max))
    best = records[int(obs.argmax())].copy()
    best.update(_linear(x, y, segments))
    return records, best


def _holm(entries, src, dst):
    # Leave untestable linear comparisons in the family size.
    bound = 0.0
    for k, item in enumerate(sorted(entries, key=lambda d: 2 if d[src] is None else d[src])):
        if item[src] is None:
            item[dst] = None
        else:
            bound = max(bound, min(1.0, item[src] * (len(entries) - k)))
            item[dst] = bound


def analyze(rows, *, seed=0, columns=None, sample_step=1, lags=(1, 2, 4, 8),
            null_draws=499, bins=None):
    """Compare directed pairs, with within-segment circular-shift controls.

    Provide a single run with strictly increasing integer ticks. Missing or
    nonfinite fields break that pair's segments. sample_step is in native ticks.
    Explicit columns select 2 to 8 fields. Defaults select up to five.
    """
    sample_step = _integer(sample_step, "sample_step", 1)
    null_draws = _integer(null_draws, "null_draws", 1, 9999)
    lags = tuple(sorted({_integer(i, "lag", 1, 1024) for i in lags}))
    if not 1 <= len(lags) <= 16:
        raise ValueError("Choose 1 through 16 distinct lags")
    if bins is not None:
        bins = _integer(bins, "bins", 2, 16)
    ticks = []
    fields = set()
    for row in rows:
        t = row.get("tick")
        if isinstance(t, bool) or not isinstance(t, Integral):
            raise ValueError("flow requires an integer tick per row")
        if ticks and int(t) <= ticks[-1]:
            raise ValueError("Split runs or resolve duplicate and reversed ticks before flow")
        ticks.append(int(t))
        fields.update(row)
    contiguous = np.zeros(len(ticks), dtype=bool)
    contiguous[1:] = [b - a == sample_step for a, b in zip(ticks, ticks[1:])]
    gaps = max(0, len(ticks) - 1 - int(contiguous.sum()))
    warnings = []
    if gaps:
        warnings.append(f"{gaps} tick intervals differ from step {sample_step}. These split segments.")
    if columns is None:
        names = [n for n in fields if n.lower() not in _EXCLUDE and
                 not n.lower().endswith(("_id","_hash","_sha","_sha256","_digest")) and
                 not n.lower().startswith(("exo_", "timestamp_", "wall_", "tick_"))]
        rank = {v: i for i, v in enumerate(_PRIORITY)}
        names.sort(key=lambda n: (rank.get(n, len(rank)), n))
    else:
        names = list(columns)
        if (isinstance(columns, str) or not 2 <= len(names) <= 8 or
                len(set(names)) != len(names) or not set(names) <= (fields - {"tick"})):
            raise ValueError("Select 2–8 distinct existing measurement columns")
    selected, inventory = {}, []
    minimum = max(16, 2 * max(lags))
    for name in names:
        record = dict(channel=name, finite=None, usable=None, status="auto_limit", duplicate_of=None)
        inventory.append(record)
        if columns is None and len(selected) >= 5:
            continue
        x = np.fromiter((_number(r.get(name)) for r in rows), dtype=float, count=len(ticks))
        ok = np.isfinite(x)
        seg = _segments(ok, contiguous, minimum)
        record.update(finite=int(ok.sum()), usable=sum(b - a for a, b in seg))
        if record["usable"] < max(64, minimum):
            record["status"] = "short_or_missing"
        elif x[ok].max() == x[ok].min():
            record["status"] = "constant"
        else:
            # Avoid spending an automatic slot on an affine duplicate such as
            # vt_unique and vt_coverage at constant neuron count. Explicit
            # columns are always retained under their own producer names.
            duplicate = None
            if columns is None:
                for key, ref in selected.items():
                    if not np.array_equal(np.isfinite(ref), ok):
                        continue
                    a, b = ref[ok], x[ok]
                    a = a / np.max(np.abs(a))
                    b = b / np.max(np.abs(b))
                    a -= a.mean()
                    b -= b.mean()
                    na, nb = np.sqrt(np.sum(a*a)), np.sqrt(np.sum(b*b))
                    if na and nb and np.max(np.abs(a/na - np.sign(np.sum(a*b))*b/nb)) < 1e-12:
                        duplicate = key
                        break
            if duplicate is None:
                selected[name] = x
                record["status"] = "selected"
            else:
                record.update(status="affine_duplicate", duplicate_of=duplicate)
    if any(r["status"] == "auto_limit" for r in inventory):
        warnings.append("Automatic flow selection is capped at five. See flow_channels or pass columns.")
    pairs, sweep = [], []
    for source, x in selected.items():
        for target, y in selected.items():
            if source == target:
                continue
            seg = _segments(np.isfinite(x) & np.isfinite(y), contiguous, minimum)
            count = sum(b - a for a, b in seg)
            if count < max(64, minimum):
                continue
            k = bins or min(8, max(2, int(np.cbrt(count / 8))))
            out = _direction(source, target, x, y, seg, lags, seed, null_draws, k)
            if out is not None:
                rows_lag, best = out
                for rec in rows_lag + [best]:
                    rec["lag_ticks"] = sample_step * rec["lag_samples"]
                    rec["requested_bins"] = k
                sweep.extend(rows_lag)
                pairs.append(best)
    _holm(pairs, "p_maxlag", "p_holm")
    _holm(pairs, "p_f_lag5", "p_f_holm")
    pairs.sort(key=lambda d: (d["p_holm"], -d["excess_bits"]))
    metrics = dict(n_rows=len(ticks), sample_step=sample_step, tick_breaks=gaps,
                   n_channels=len(selected), n_directed_pairs=len(pairs),
                   min_segment=minimum, shift_draws_requested=null_draws,
                   n_testable_lag5=sum(p["p_f_lag5"] is not None for p in pairs))
    if len(pairs) < len(selected) * (len(selected) - 1) or not pairs:
        warnings.append("Insufficient overlapping, varying samples for one or more flow pairs. "
                        "Use a single run with at least 64 observations and check sample_step.")
    if pairs:
        floor = min(1.0, len(pairs) / (max(p["rotations"] for p in pairs) + 1))
        metrics["holm_resolution_floor"] = floor
        if floor > 0.05:
            warnings.append(f"The smallest attainable Holm-adjusted shift p is at least {floor:.4g}. "
                            "For a finer test, preselect fewer pairs or raise null_draws on longer runs.")
        warnings.append("Lagged association depends on sampling, stationarity and shared drivers. "
                        "The shift control assumes rotational exchangeability within each segment.")
    joint = []
    if len(selected) >= 2:
        matrix = np.column_stack(list(selected.values()))
        matrix = matrix[np.isfinite(matrix).all(axis=1)]
        try:
            stats = gaussian_information(matrix)
            joint.append(dict(n_complete=len(matrix), n_columns=len(selected), **stats))
        except ValueError as exc:
            warnings.append(f"Gaussian joint information unavailable. {exc}")
    windows = []
    if len(selected) >= 2 and len(ticks) >= 150:
        # Keep the original 150/10 schedule for ordinary inputs. Only increase
        # stride for very long files so the report stays below 2,000 windows.
        stride = max(10, math.ceil((len(ticks) - 149) / 2000))
        metrics["information_stride"] = stride
        windows = list(information_windows(np.column_stack(list(selected.values())),
                                           ticks, stride=stride, sample_step=sample_step))
        metrics["information_valid"] = sum(w["status"] == "ok" for w in windows)
        metrics["information_rejected"] = len(windows) - metrics["information_valid"]
    return dict(metrics=metrics, tables=dict(flow_channels=inventory, flow_lags=sweep,
                flow_pairs=pairs, flow_joint=joint, flow_windows=windows), warnings=warnings)
