"""Measured structural basins and retrospective event complexity."""
from __future__ import annotations

import numpy as np

from .dynamics_core import lz_norm


def _fields(names, groups):
    found = [next((k for k in aliases if k in names), None) for aliases in groups]
    return found if all(found) else None


def structural_basins(ticks, names, column, warnings):
    """Partition ordered snapshots in standardized edge-count / Gini space.

    Observations can be sparse in tick time. A switch is localized to the
    interval between observations, with its upper bound reported as a tick.
    """
    fields = _fields(names, [
        ("nnz", "nnz_edges", "active_edges", "edges_active"),
        ("gini_out", "deg_gini_out", "gini_out_degree"),
        ("N", "node_count", "neuron_count", "neurons"),
    ])
    if not fields:
        return {}, {}
    edges, gini, nodes = (column(k) for k in fields)
    if (len(ticks) < 3 or not all(np.isfinite(x).all() for x in [edges, gini, nodes])
            or np.any(nodes <= 0) or np.any(edges < 0) or np.any(edges > nodes**2)
            or np.any((gini < 0) | (gini > 1)) or np.any(nodes != np.floor(nodes))
            or np.any(edges != np.floor(edges)) or np.ptp(edges) == 0 or np.ptp(gini) == 0):
        warnings.append("Structural basins skipped. Supply at least three complete valid "
                        "snapshots with varying edge count and outgoing degree Gini.")
        return {}, {}
    if np.ptp(nodes):
        warnings.append("Neuron count varies. Raw edge-count basins can reflect population size.")
    data = np.column_stack((edges, gini))
    z = (data - data.mean(axis=0)) / data.std(axis=0)
    # Geometric two-centroid partition with deterministic extrema starts.
    best = None
    for score in [z[:, 0], z[:, 1], z[:, 0] + z[:, 1], z[:, 0] - z[:, 1]]:
        centers = z[[score.argmin(), score.argmax()]]
        last = None
        for _ in range(64):
            dist0 = np.sum((z - centers[0])**2, axis=1)
            dist1 = np.sum((z - centers[1])**2, axis=1)
            split = dist0 > dist1
            if split.all() or not split.any():
                break
            if np.array_equal(last, split):
                loss = float(np.minimum(dist0, dist1).sum())
                if best is None or loss < best[0]:
                    best = loss, split
                break
            centers = np.stack((z[~split].mean(axis=0), z[split].mean(axis=0)))
            last = split
    if best is None:
        warnings.append("Structural partition did not converge.")
        return {}, {}
    loss, dense = best
    diff = edges[dense].mean() - edges[~dense].mean()
    if diff == 0:
        warnings.append("The two structural clusters have equal mean edge count.")
        return {}, {}
    if diff < 0:
        dense = ~dense
    centers = []
    for label, mask in (("dense", dense), ("sparse", ~dense)):
        centers.append(dict(basin=label, snapshots=int(mask.sum()),
                            mean_edges=float(edges[mask].mean()), mean_gini=float(gini[mask].mean()),
                            edge_column=fields[0], gini_column=fields[1], node_column=fields[2]))
    starts = np.r_[0, np.flatnonzero(np.diff(dense)) + 1]
    dwells = []
    for i, j in zip(starts, np.r_[starts[1:], len(ticks)]):
        dwells.append(dict(basin="dense" if dense[i] else "sparse", snapshots=int(j-i),
                           start_tick=int(ticks[i]), end_tick=int(ticks[j-1]),
                           prior_observation_tick=int(ticks[i-1]) if i else None,
                           displacement_z=float(np.linalg.norm(z[i]-z[i-1])) if i else None))
    return (dict(basin_transitions=len(dwells)-1, basin_sse_z=loss),
            dict(basins=centers, basin_dwells=dwells))


_EPCI = [
    ("connectome_entropy", "entropy", "conn_entropy"),
    ("complexity_cycles", "complexity", "cycle_count"),
    ("firing_var", "firing_variance"),
    ("active_synapses", "synapse_count"),
    ("vt_unique", "void_unique", "unique_visits"),
    ("sie_v2_reward_mean", "reward_mean"),
    ("sie_novelty", "novelty"),
    ("text_emissions", "text_emission_count", "utd_text_count"),
]


def event_complexity(ticks, names, column, seed, warnings):
    """Dashboard ePCI under retrospective calibration with event-free controls."""
    fields = _fields(names, _EPCI)
    if not fields or len(ticks) < 256:
        return {}, {}
    matrix = np.column_stack([column(k) for k in fields[:-1]])
    trigger = column(fields[-1])
    valid = np.isfinite(matrix).all(axis=1) & np.isfinite(trigger)
    # Invalid rows are excluded from both calibration and measurement.
    if not valid.any():
        warnings.append("Event complexity lacks a complete seven-channel row with event counts.")
        return {}, {}
    calibrate = matrix[valid]
    std = calibrate.std(axis=0)
    z = (matrix - calibrate.mean(axis=0)) / np.where(std > 0, std, 1)
    event = trigger >= 20
    invalid = np.r_[0, np.cumsum(~valid)]
    above = np.r_[0, np.cumsum(event)]
    complete = ((invalid[256:] == invalid[:-256]) &
                (ticks[255:] - ticks[:-255] == 255))
    active = np.flatnonzero(complete & event[:len(complete)])
    chosen = []
    for i in active:
        if not chosen or ticks[i] - ticks[chosen[-1]] >= 128:
            chosen.append(int(i))
    if not chosen:
        return {"epci_events": 0}, {}
    # A full reference interval may contain subthreshold text, never a trigger.
    quiet = np.flatnonzero(complete & (trigger[:len(complete)] == 0) &
                           (above[256:] == above[:-256]))
    nearest = np.searchsorted(chosen, quiet)  # Exclude overlap with earlier event responses.
    earlier = np.array(chosen)[np.maximum(0, nearest-1)]
    quiet = quiet[(nearest == 0) | (quiet - earlier >= 256)]
    rng = np.random.default_rng(seed)
    if len(quiet) > 200:
        quiet = np.sort(rng.choice(quiet, 200, replace=False))
    if not len(quiet):
        warnings.append("No complete event-free ePCI reference window was available.")
    measurements, summary = [], dict(epci_events=len(chosen), epci_baselines=len(quiet))
    for label, offsets in (("event", chosen), ("baseline", quiet)):
        scores = []
        for i in offsets:
            score = lz_norm((z[i:i+256] > 2.0).ravel(order="C"))
            scores.append(score)
            measurements.append(dict(kind=label, start_tick=int(ticks[i]),
                                     end_tick=int(ticks[i+255]), lz_norm=score,
                                     text_field=fields[-1], channels=",".join(fields[:-1])))
        summary["epci_"+label+"_mean"] = float(np.mean(scores)) if scores else None
    return summary, {"epci": measurements}


def recurrence(ticks, names, column, seed, warnings, *, epochs=None):
    """Dashboard state projections with F13 recurrence on contiguous observations.

    Standardize across all eligible complete rows. Never count a pair across a
    tick gap, excluded row or supplied epoch boundary. No n-by-n distance matrix.
    """
    from scipy.signal import find_peaks

    given = _fields(names, [("PC1", "pc1"), ("PC2", "pc2"), ("PC3", "pc3")])
    source = "supplied_pc"
    fields = given or []
    if not given:
        source = "telemetry_svd"
        aliases = [_EPCI[i] for i in (0, 1, 2, 4)] + [
            ("active_edges", "nnz", "edges_active"), _EPCI[5],
        ]
        for group in aliases:
            key = next((k for k in group if k in names), None)
            if key:
                values = column(key)
                valid = values[np.isfinite(values)]
                if len(valid) >= 50 and np.ptp(valid):
                    fields.append(key)
    if len(fields) < 3 or len(ticks) < 50:
        return {}, {}

    data = np.column_stack([column(k) for k in fields])
    valid = np.isfinite(data).all(axis=1)
    complete = data[valid]
    if len(complete) < 50 or (np.ptp(complete, axis=0) == 0).any():
        warnings.append("State recurrence requires three varying directions and 50 complete rows.")
        return {}, {}
    labels = np.asarray(epochs if epochs is not None else ["all"] * len(ticks))
    adjacent = ((np.diff(ticks) == 1) & valid[1:] & valid[:-1]
                & (labels[1:] == labels[:-1]))
    starts = np.flatnonzero(valid & ~np.r_[False, adjacent])
    stops = np.flatnonzero(valid & ~np.r_[adjacent, False]) + 1
    spans = [(int(a), int(b)) for a, b in zip(starts, stops) if b-a >= 50]
    if not spans:
        return {}, {}
    if len(spans) > 8:
        warnings.append("Recurrence summarized the eight longest uninterrupted spans.")
        spans = sorted(sorted(spans, key=lambda ab: ab[0]-ab[1])[:8])

    z = (complete - complete.mean(axis=0)) / complete.std(axis=0)
    tables = {"recurrence": [], "recurrence_peaks": [], "state_segments": []}
    if not given:
        left, s, right = np.linalg.svd(z, full_matrices=False)
        if s[2] <= s[0]*max(z.shape)*np.finfo(float).eps:
            warnings.append("State recurrence skipped because the telemetry rank is below three.")
            return {}, {}
        loadings = []
        for i in range(3):
            sign = np.sign(right[i, np.argmax(np.abs(right[i]))])
            left[:, i] *= sign
            loadings.append(dict(component=i+1, explained_fraction=float(s[i]**2/(s@s)),
                                 **{k: float(v*sign) for k, v in zip(fields, right[i])}))
        tables["pca_loadings"] = loadings
        pc = left[:, :3] * s[:3]
        z = (pc - pc.mean(axis=0)) / pc.std(axis=0)

    # Common PC1/PC2 grid across segments. Z coordinates preserve linear cell
    # assignments, except at floating bin boundaries, so use source PCs directly.
    grid_data = complete if given else pc
    cells = np.zeros(len(ticks), dtype=np.int64)
    for vector in grid_data[:, :2].T:
        bounds = np.linspace(vector.min(), vector.max(), 33)
        bins = np.searchsorted(bounds, vector, side="right") - 1
        cells[valid] = 32 * cells[valid] + np.clip(bins, 0, 31)
    tables["return_cells"] = []
    coordinates = np.empty((len(ticks), 3))
    coordinates[valid] = z
    for segment, (a, b) in enumerate(spans):
        points = coordinates[a:b]
        n = b-a
        rng = np.random.default_rng(seed)
        i = rng.integers(0, n, 50000)
        j = rng.integers(0, n, 50000)
        base = float(np.mean(np.linalg.norm(points[i]-points[j], axis=1) <= .5))
        rates = []
        # Preserve F13's full 1..600 lag range and report the support at each lag.
        for lag in range(1, min(600, n-1)+1):
            distances = np.linalg.norm(points[:-lag] - points[lag:], axis=1)
            rate = float(np.mean(distances <= .5))
            rates.append(rate)
            tables["recurrence"].append(dict(segment=segment, lag=lag, pairs=n-lag,
                                              recurrence_rate=rate, excess=rate-base))
        peaks, props = find_peaks(rates[9:], prominence=.01, distance=8)
        ranked = [(rates[i+9], float(prom), int(i+10))
                  for i, prom in zip(peaks, props["prominences"])]
        for rate, prom, lag in sorted(ranked, key=lambda x: (-x[0], -x[1]))[:15]:
            tables["recurrence_peaks"].append(dict(segment=segment, lag=lag, pairs=n-lag,
                                                   recurrence_rate=rate, prominence=prom,
                                                   excess=rate-base))
        local = cells[a:b]
        visits = np.bincount(local, minlength=1024)
        returns = np.zeros(1024, dtype=int)
        for lag in range(20, min(200, n-1)+1):
            hits = local[:-lag][local[:-lag] == local[lag:]]
            returns += np.bincount(hits, minlength=1024)
        total = int(returns.sum())
        order = np.argsort(-returns, kind="stable")
        for rank, cell in enumerate(order[:20], 1):
            if returns[cell] == 0:
                break
            tables["return_cells"].append(dict(segment=segment, rank=rank,
                                               x_bin=int(cell//32), y_bin=int(cell%32),
                                               visits=int(visits[cell]), returns=int(returns[cell]),
                                               share=float(returns[cell]/total)))
        tables["state_segments"].append(dict(segment=segment, n=n, epoch=str(labels[a]),
                                             returns_20_200=total,
                                             top10_return_share=float(returns[order[:10]].sum()/total)
                                                 if total else None,
                                             top10_occupancy_share=float(np.sort(visits)[-10:].sum()/n),
                                             start_tick=int(ticks[a]), end_tick=int(ticks[b-1]),
                                             source=source, fields=",".join(fields),
                                             baseline_random_pair_rr=base,
                                             mean_rr=float(np.mean(rates)), peaks=len(peaks)))
    return dict(state_segments=len(spans), state_complete=len(complete),
                state_lag_rows=sum(b-a for a, b in spans)), tables


def correlation_dimension(names, column, seed):
    """Correlation integral on observed entropy, complexity and firing variance.

    Uses bounded sampling of distinct observation indices. A log-log slope over
    this finite range is an embedding-specific diagnostic.
    """
    fields = _fields(names, _EPCI[:3])
    if not fields:
        return {}, {}
    data = np.column_stack([column(k) for k in fields])
    data = data[np.isfinite(data).all(axis=1)]
    if len(data) < 100 or np.any(np.ptp(data, axis=0) == 0):
        return {}, {}
    z = (data - data.mean(axis=0)) / data.std(axis=0)
    rng = np.random.default_rng(seed)
    a = rng.integers(0, len(z), 50000)
    b = rng.integers(0, len(z)-1, len(a))
    b += b >= a
    distances = np.sort(np.linalg.norm(z[a] - z[b], axis=1))
    positive = distances[distances > 0]
    if len(positive) < 100:
        return {}, {}
    low, high = np.quantile(positive, [.02, .75])
    if low >= high:
        return {}, {}
    radii = np.geomspace(low, high, 24)
    fractions = np.searchsorted(distances, radii, side="right") / len(distances)
    fit = (fractions > .005) & (fractions < .7)
    slope = None
    if fit.sum() >= 5 and np.ptp(np.log(radii[fit])) > 1e-10:
        slope = float(np.polyfit(np.log(radii[fit]), np.log(fractions[fit]), 1)[0])
    return (dict(d2_scalar_proxy=slope, d2_complete_rows=len(data), d2_pairs=len(a),
                 d2_fields=",".join(fields)), {"correlation_integral": [
                     dict(epsilon=float(r), fraction=float(f), fit=bool(v))
                     for r, f, v in zip(radii, fractions, fit)
                 ]})
