"""Tie-invariant structural hubs and firing windows from closed native recordings.

All clocks are zero-based native ticks. Structural measurements
are post-update undirected degrees. The last five complete 60-tick windows give
four late departure fractions. A firing window is compared to the last graph
before it and the final graph in it. Only positive scores can enter a ranking.
"""
from collections import Counter
from hashlib import sha256
from itertools import chain, islice, repeat
import json
from pathlib import Path
from . import nexus_paths as paths_io
from statistics import mean

import numpy as np

from . import pulse, trails
from .graph import load_snapshot
from .graph_hdf import _canonical
from .pulse import _require

K, WINDOW, LATE = 20, 60, 300


def _root(path):
    return path / "run" if paths_io.one(path / "run", "germ.json").is_file() else path


def _saves(root):
    return sorted(p for p in (root / "engrams").glob("*") if p.suffix in (".h5", ".hdf5"))


def supports(path):
    """Auto-select closed sparse edit cohorts, without parsing pulse bodies.

    Earlier membrane runs do not journal topology edits. Explicit selection
    also permits unfamiliar sources when they supply the required records.
    """
    root = _root(Path(path))
    try:
        cfg = json.loads((paths_io.one(root, "germ.json")).read_bytes())["initial_configuration"]
        if cfg.get("launch_mode") != "membrane" or not _saves(root) or not trails.supports(root):
            return False
        groups = pulse._groups(root, [])
        return all(end for _, end in groups) and groups[0][1]["start"] == 0
    except (OSError, ValueError, AttributeError, TypeError, KeyError):
        return False


def top(scores, k=K):
    """Stable order for display only. Return ranked, definite, possible, cutoff."""
    scores = np.asarray(scores, dtype=np.int64)
    _require(scores.ndim == 1 and len(scores) and k > 0 and np.all(scores >= 0), "bad scores")
    order = np.argsort(-scores, kind="stable")
    ranked = [int(i) for i in order[:k] if scores[i] > 0]
    cut = int(scores[order[k-1]]) if len(scores) >= k else 0
    possible = set(np.flatnonzero(scores >= max(1, cut)).tolist())
    certain = possible if len(possible) <= k else set(np.flatnonzero(scores > cut).tolist())
    return ranked, certain, possible, cut


def overlap_bounds(one, two):
    """Exact extrema across every legal pair of top-K tie resolutions.

    Given how many common tied cells each side takes, its other free slots
    can be assigned inside/outside the other side's mandatory cells. The
    common tied choices then overlap by at least i+j-q and at most min(i,j).
    """
    u, a, may1 = one[:3]
    v, c, may2 = two[:3]
    b, d = may1-a, may2-c
    q = len(b & d)

    def options(size, must, ties, target, tied):
        cross = len(ties & target)
        outside = len(ties - (target | tied))
        for take in range(min(q, size-len(must))+1):
            left = size-len(must)-take
            if 0 <= left <= cross+outside:
                yield take, max(0, left-outside), min(left, cross)

    fixed = len(a & c)
    bounds = [(fixed+l+r+max(0, i+j-q), fixed+L+R+min(i, j))
              for i, l, L in options(len(u), a, b, c, d)
              for j, r, R in options(len(v), c, d, a, b)]
    lo, hi = min(z[0] for z in bounds), max(z[1] for z in bounds)
    _require(lo <= len(set(u) & set(v)) <= hi, "inconsistent tie bounds")
    return lo, hi


def _snapshots(files, fingerprint, n, steps):
    """Cache hashes, retaining one sparse topology to invert the initial edits."""
    digests = {}
    branch = None
    anchor = None
    for file in files:
        snapshot = load_snapshot(file)
        c, graph = snapshot.clocks, snapshot.adjacency
        t = c["tick"]
        _require(c["layout"] == "engram-v2" and c["germ_sha256"] == fingerprint,
                 "Engram and Germ disagree")
        _require(branch in (None, c["branch_id"]) and -1 <= t < steps and t not in digests,
                 "Mixed branches, duplicate or out-of-range checkpoint")
        branch = c["branch_id"]
        _require(graph.shape == (n, n) and not graph.diagonal().any() and (graph != graph.T).nnz == 0,
                 "Require a simple undirected topology")
        rows, cols = graph.nonzero()
        keep = rows < cols
        ids = rows[keep].astype(np.int64)*n + cols[keep]
        digests[t] = _edge_hash(ids, n)
        if anchor is None or t < anchor[0]:
            anchor = (t, set(ids.tolist()))
    _require(anchor is not None, "Need at least one full HDF5 Engram")
    return anchor, digests


def _edge_hash(edges, n):
    dtype = "<i4" if n*n <= 2**31 else "<i8"
    return sha256(np.sort(np.fromiter(edges, dtype=dtype, count=len(edges))).tobytes()).hexdigest()


def _rows(root, files, digest, n):
    """Retain only projected edits and spike identities while finding the birth graph."""
    for expected, (t, native, r) in enumerate(pulse._records(root, files, digest, [])):
        _require(native and t == expected and "topology_edits" in r, "Need intact native edits from tick 0")
        removed, added = set(), set()
        for op, i, j, _ in r["topology_edits"]:
            _require(type(i) is type(j) is int and 0 <= i < n and 0 <= j < n and i != j,
                     f"bad endpoints at tick {t}")
            key = min(i, j)*n + max(i, j)
            dest = removed if op == "remove" else added
            _require(op in ("add", "remove") and key not in dest and not (op == "remove" and key in added),
                     f"invalid or duplicate topology edit at tick {t}")
            dest.add(key)
        firing = {s[1] for s in r["spikes"]}
        _require(len(firing) == len(r["spikes"]) and all(type(i) is int and 0 <= i < n for i in firing),
                 f"invalid or duplicate firing at tick {t}")
        yield t, removed, added, firing, r["structural_edges"]


def _observer(file):
    if file is None:
        yield from repeat(None)
    else:
        with file.open("rb") as f:
            for line in f:
                row = json.loads(line)
                _require(isinstance(row, dict), "invalid graph observer record")
                yield row


def _degrees(rows, snapshot, digests, n, observer):
    cutoff, live = snapshot
    prefix = list(islice(rows, cutoff+1))
    _require(len(prefix) == cutoff+1, "Missing pulse rows before the first checkpoint")
    for _, removed, added, _, _ in reversed(prefix):
        _require(added <= live and (removed-added).isdisjoint(live), "Inconsistent checkpoint history")
        live.difference_update(added)
        live.update(removed)
    keys = np.fromiter(live, dtype=np.int64)
    degree = np.bincount(np.concatenate([keys//n, keys%n]), minlength=n)
    if -1 in digests:
        _require(_edge_hash(live, n) == digests[-1], "Birth graph mismatch")
    for row in chain(prefix, rows):
        t, removed, added, firing, edges = row
        _require(removed <= live and (added-removed).isdisjoint(live), f"invalid edit at tick {t}")
        for batch, delta in ((removed, -1), (added, 1)):
            for key in batch:
                i, j = divmod(key, n)
                degree[i] += delta
                degree[j] += delta
        live.difference_update(removed)
        live.update(added)
        _require(len(live) == edges, f"link count mismatch at tick {t}")
        g = next(observer, False)
        _require(g is not False, "short graph observer log")
        if t in digests or g is not None:
            fingerprint = _edge_hash(live, n)
            if t in digests:
                _require(fingerprint == digests[t], f"Engram mismatch at tick {t}")
            if g is not None:
                _require(g["tick"] == t and g["edges"] == edges and g["degree"] == degree.tolist()
                         and g["edge_sha256"] == fingerprint and g["added"] == len(added-removed)
                         and g["removed"] == len(removed-added), f"graph observer mismatch at tick {t}")
        yield t, degree, firing
    _require(next(observer, False) in (None, False), "long graph observer log")


def _ids(cells):
    return " ".join(map(str, cells))


def _window(start, prior, final, freq):
    f, u, v, cut = rank = top(freq)
    s, x, _, _ = final
    active = set(np.flatnonzero(freq).tolist())
    lo0, hi0 = overlap_bounds(prior, rank)
    lo1, hi1 = overlap_bounds(final, rank)
    row = dict(start=start, end=start+WINDOW-1, structural_top20=_ids(s), functional_top20=_ids(f),
               functional_top_counts=_ids(freq[f]), functional_cutoff=cut, definite_functional=_ids(sorted(u)),
               possible_functional=_ids(sorted(v)), cells_fired=len(active), firing_ids=_ids(sorted(active)),
               structural_functional_shared=len(set(s) & set(f)), definitely_shared=len(u & x),
               prior_degree_tick=start-1, prior_structural_top20=_ids(prior[0]),
               shared_before_min=lo0, shared_before_max=hi0, shared_end_min=lo1, shared_end_max=hi1)
    return row, active, u


def measure(rows, n, steps):
    """Each row is (tick, post-update degree vector, set of firing IDs)."""
    first = steps % WINDOW or WINDOW
    late = max(0, steps-LATE)
    degree_ticks, hubs, departure = [], [], []
    entered, left, returned = {}, {}, {}
    awaiting_exit = set()
    certain_counts, firing_counts, late_counts, functional_counts = Counter(), Counter(), Counter(), Counter()
    previous = None
    freq = np.zeros(n, dtype=np.int64)
    prior = None
    for t, degree, firing in rows:
        _require(t == len(degree_ticks) < steps and len(degree) == n, "tick or degree population mismatch")
        ranked, sure, possible, cut = rank = top(degree)
        # A possible-but-uncertain rank proves neither departure nor return.
        for i in awaiting_exit - possible:
            left[i] = t
            awaiting_exit.remove(i)
        for i in sure:
            if i not in entered:
                entered[i] = t
                awaiting_exit.add(i)
            if i in left:
                returned.setdefault(i, t)
        certain_counts.update(sure)
        firing_counts.update(firing)
        if t >= late:
            late_counts.update(firing)
        degree_ticks.append(dict(tick=t, degree_cutoff=cut, degree_top20=_ids(ranked),
                                 definite_top20=_ids(sorted(sure)), possible_count=len(possible),
                                 possible_top20=_ids(sorted(possible))))
        if t == first-1:
            prior = rank
        if t < first:
            continue
        for i in firing:
            freq[i] += 1
        if (t+1-first) % WINDOW:
            continue
        a = t+1-WINDOW
        h, active, mandatory = _window(a, prior, rank, freq)
        functional_counts.update(mandatory)
        hubs.append(h)
        has_prior = previous is not None
        loss = len(previous-active) if has_prior else None
        departure.append(dict(start=a, end=t, prior_start=a-WINDOW if has_prior else None,
                              prior_end=a-1 if has_prior else None, prior_active=len(previous) if has_prior else None,
                              cells_fired=len(active), shared=len(previous & active) if has_prior else None,
                              leaving=loss, fraction_leaving=loss/len(previous) if previous else None,
                              late_pair=has_prior and a-WINDOW >= late))
        previous, prior = active, rank
        freq.fill(0)
    _require(len(degree_ticks) == steps, "incomplete recording")
    late_values = [r["fraction_leaving"] for r in departure if r["late_pair"] and r["fraction_leaving"] is not None]
    metrics = dict(ticks=steps, cells=n, definite_degree_hubs=len(entered), definite_returners=len(returned),
                   late_start=late, late_firing_cells=len(late_counts),
                   late_active_departure=mean(late_values) if late_values else None,
                   windows=len(hubs), window_ticks=WINDOW, late_windows=sum(h["start"] >= late for h in hubs),
                   late_departure_pairs=len(late_values),
                   positive_overlap_windows=sum(h["shared_end_min"] > h["shared_before_max"] for h in hubs),
                   negative_overlap_windows=sum(h["shared_end_max"] < h["shared_before_min"] for h in hubs))
    for key in ("shared_before_min", "shared_before_max", "shared_end_min", "shared_end_max"):
        metrics["mean_"+key] = mean(r[key] for r in hubs) if hubs else None
    witnesses = [dict(cell=i, first_definite=entered[i], first_definitely_out=left[i], first_return=returned[i])
                 for i in sorted(returned)]
    counts = [dict(cell=i, firings=firing_counts[i], late_firings=late_counts[i],
                   definite_structural_ticks=certain_counts[i], definite_functional_windows=functional_counts[i])
              for i in range(n)]
    warnings = []
    if len(late_values) < 4:
        warnings.append("Fewer than four late comparisons with a nonempty prior set. Undefined fractions are excluded.")
    if not hubs:
        warnings.append("Need a full 60-tick window with an observed preceding degree ranking.")
    return dict(metrics=metrics, tables=dict(degree_ticks=degree_ticks, hubs=hubs, active_departures=departure,
                                            returners=witnesses, label_counts=counts), warnings=warnings)


def analyze(path, *, seed=0):
    """Read a native run directory, or its parent with optional graph.jsonl."""
    path = Path(path)
    root = _root(path)
    files = [paths_io.one(root, "germ.json")]
    germ = json.loads(files[0].read_bytes())
    fingerprint = germ.pop("germ_sha256")
    cfg = germ["initial_configuration"]
    n = cfg["N"]
    _require(sha256(_canonical(germ)).hexdigest() == fingerprint and type(n) is int and n > 0,
             "Germ digest or cell count mismatch")
    groups = pulse._groups(root, [])
    _require(all(end and end["runtime"] == cfg["runtime"] for _, end in groups)
             and groups[0][1]["start"] == 0, "Need a closed run from birth with a matching Germ")
    steps = groups[-1][1]["next_tick"]
    _require(type(steps) is int and steps > 0, "invalid final tick")
    saves = _saves(root)
    anchor, digests = _snapshots(saves, fingerprint, n, steps)
    files.extend(saves)
    graph = paths_io.one(path, "graph.jsonl")
    if graph.is_file():
        files.append(graph)
    h = sha256()
    rows = _rows(root, files, h, n)
    result = measure(_degrees(rows, anchor, digests, n, _observer(graph if graph.is_file() else None)), n, steps)
    result["metrics"].update(seed=cfg["seed"], pulse_sha256=h.hexdigest(), saves_checked=len(saves),
                             graph_observer_checked=graph.is_file())
    result["inputs"] = files
    return result
