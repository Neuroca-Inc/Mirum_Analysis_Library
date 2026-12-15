"""Offline sparse topology analysis for VDM checkpoints and detached Mirum graphs."""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
import re
from zipfile import ZipFile, BadZipFile

import numpy as np
from scipy import sparse

from .graph_geometry import projection
from .graph_hdf import MAX_BYTES, read_hdf

_FORMATS = {".h5", ".hdf5", ".npz", ".json"}
_STATE = re.compile(r"state_(\d+)$")
_SEQUENCE = re.compile(r"(?:\.s|_s)(\d+)(?:\.t|_t)(\d+)(?:_\d{8}T\d{6}Z)?$")


def _paths(path):
    if path.is_file() and path.suffix.lower() in _FORMATS:
        return [path]
    if not path.is_dir():
        raise ValueError("Expected a snapshot directory or an HDF5, NPZ or JSON CSR file")

    def key(p):
        m = _STATE.fullmatch(p.stem) or _SEQUENCE.search(p.stem)
        return (int(m[1]) if m else -1, p.name)

    files = [p for p in path.iterdir() if p.is_file() and not p.is_symlink()
             and (p.suffix.lower() in {".h5", ".hdf5", ".npz"}
                  or (p.suffix.lower() == ".json" and _STATE.fullmatch(p.stem)))]
    if not files:
        raise ValueError("No direct HDF5, NPZ or state_<tick>.json snapshots in directory")
    return sorted(files, key=key)


def _integer(v, label):
    if isinstance(v, bool) or not isinstance(v, (int, np.integer)):
        raise ValueError(f"{label} must be integral")
    return int(v)


def _csr_array(a, name):
    if isinstance(a, list) and any(type(v) is not int for v in a):
        raise ValueError(f"{name} must contain integers")
    x = np.asarray(a)
    if x.ndim != 1 or (x.size and x.dtype.kind not in "iu"):
        raise ValueError(f"{name} must be a 1-D integer vector")
    if x.size and (x.min() < 0 or x.max() > np.iinfo(np.int64).max):
        raise ValueError(f"{name} outside signed 64-bit nonnegative range")
    return x.astype(np.int64, copy=False)


def _unique(items):
    mapping = dict(items)
    if len(mapping) != len(items):
        raise ValueError("Repeated JSON key")
    return mapping


def _load(path):
    suffix = path.suffix.lower()
    if suffix in {".h5", ".hdf5"}:
        return read_hdf(path)
    if suffix == ".npz":
        with ZipFile(path) as z:
            if len(set(z.namelist())) != len(z.namelist()) or any(
                    f.file_size > MAX_BYTES for f in z.infolist()):
                raise ValueError("Repeated or oversized NPZ member")
            for name in ("row_ptr", "col_idx", "W", "node_field_W", "N", "tick"):
                if name + ".npy" not in z.namelist():
                    continue
                info = z.getinfo(name + ".npy")
                with z.open(info) as arr:
                    fmt = np.lib.format
                    version = fmt.read_magic(arr)
                    if version not in ((1, 0), (2, 0)):
                        raise ValueError("Expected a numeric NPY 1.0 or 2.0 member")
                    header = fmt.read_array_header_1_0 if version == (1, 0) else fmt.read_array_header_2_0
                    shape, _, dtype = header(arr)
                    if (len(shape) > 1 or dtype.kind not in "iuf"
                            or math.prod(shape) * dtype.itemsize != info.file_size - arr.tell()):
                        raise ValueError("Invalid numeric NPY payload")
        with np.load(path, allow_pickle=False) as z:
            d = {k: z[k] for k in ("row_ptr", "col_idx", "W", "node_field_W",
                                    "N", "tick") if k in z}
            for k in ("tick", "N"):
                if k in d:
                    d[k] = d[k].item()
        return dict(d, layout="npz")
    if path.stat().st_size > (32 << 20):
        raise ValueError("Use binary arrays for snapshots over 32 MiB")
    d = json.loads(path.read_bytes(), object_pairs_hook=_unique)
    if not isinstance(d, dict):
        raise ValueError("Expected a JSON CSR object")
    return {k: v for k, v in dict(d, layout="json").items() if k in {
        "layout", "row_ptr", "col_idx", "W", "node_field_W", "N", "tick", "territories"}}


def _territories(items):
    masses, keys = {}, {}
    for item in items:
        # Keep the ID distinct from the observer's key bucket.
        tid = item.get("id")
        if type(item["mass"]) not in (int, float):
            raise ValueError("Expected a scalar territory mass")
        mass = float(item["mass"])
        if tid is None:
            key = item["key"]
            if not isinstance(key, list) or len(key) != 2:
                raise ValueError("Missing ADC territory ID or key")
            tid = "key:" + json.dumps(key, separators=(",", ":"))
        else:
            tid = "id:" + str(_integer(tid, "territory ID"))
        if tid in masses or not math.isfinite(mass) or mass < 0:
            raise ValueError("Invalid ADC mass or repeated territory")
        masses[tid] = mass
        keys[tid] = json.dumps(item["key"], separators=(",", ":")) if "key" in item else None
    if not math.isfinite(sum(masses.values())):
        raise ValueError("Nonfinite total ADC mass")
    return masses, keys


@dataclass
class Snapshot:
    path: Path
    adjacency: sparse.csr_matrix
    field: np.ndarray | None
    masses: dict
    keys: dict
    clocks: dict


def load_snapshot(path):
    """Load and validate a detached simple directed CSR graph. Preserve loops."""
    path = Path(path)
    try:
        d = _load(path)
        ptr, idx = (_csr_array(d[k], k) for k in ("row_ptr", "col_idx"))
        n = ptr.size - 1
        if n < 1 or ptr[0] or ptr[-1] != idx.size or (ptr[1:] < ptr[:-1]).any():
            raise ValueError("Invalid CSR offsets or empty graph")
        if n > 4_000_000 or idx.size > 32_000_000:
            raise ValueError("Exceeds graph working bounds (4M nodes, 32M arcs)")
        if _integer(d.get("N", n), "N") != n or (idx >= n).any():
            raise ValueError("CSR vertex outside declared range")
        a = sparse.csr_matrix((np.ones(idx.size, dtype=np.uint8), idx, ptr), shape=(n, n))
        a.sort_indices()
        if not a.has_canonical_format:
            raise ValueError("Repeated arc in a simple topology")
        if "W" in d and "node_field_W" in d:
            raise ValueError("Ambiguous node field")
        w = d.get("node_field_W", d.get("W"))
        if w is None and ("node_field_W" in d or "W" in d):
            raise ValueError("Explicit node field cannot be null")
        if w is not None:
            w = np.asarray(w)
            if w.shape != (n,) or w.dtype.kind not in "iuf" or not np.isfinite(w).all():
                raise ValueError("W must be one finite number per vertex")
            w = w.astype(float)
            if np.max(np.abs(w)) > 1e140:
                raise ValueError("Field exceeds safe moment range")
        masses, keys = _territories(d.get("territories", []))
        meta = {k: d.get(k) for k in ("layout", "backend", "tick", "next_tick", "sequence",
                                      "germ_sha256", "branch_id")}
        if meta["layout"]=="engram-v2" and d.get("active_threshold") is not None:
            meta["active_threshold"]=d["active_threshold"]
        meta["has_adc"] = "territories" in d
        if meta["tick"] is not None:
            meta["tick"] = _integer(meta["tick"], "tick")
        m = _STATE.fullmatch(path.stem)
        if m and meta["layout"] != "engram-v2":
            if meta["tick"] not in (None, int(m[1])):
                raise ValueError("Filename and data ticks disagree")
            meta["tick"] = int(m[1])
        m = _SEQUENCE.search(path.stem)
        if m and meta["layout"] == "engram-v2" and (
                int(m[1]) != meta["sequence"] or int(m[2]) != meta["next_tick"]):
            raise ValueError("Filename and Engram boundary disagree")
        return Snapshot(path, a, w, masses, keys, meta)
    except (ValueError, TypeError, KeyError, OSError, BadZipFile, AttributeError,
            IndexError, OverflowError, RuntimeError) as exc:
        raise ValueError(f"{path.name}: invalid sparse snapshot ({exc})") from exc


def gini(x):
    """Ordinary Gini for nonnegative numbers, with zero for the all-zero vector."""
    v = np.asarray(x, dtype=float)
    if v.ndim != 1 or not len(v) or not np.isfinite(v).all() or np.min(v) < 0:
        raise ValueError("Expected a finite, nonnegative 1-D population")
    v = np.sort(v)
    if v[-1] == 0:
        return 0.0
    n = len(v)
    return float(max(0.0, (n + 1 - 2 * v.cumsum().sum() / v.sum()) / n))


def _corr(x, y):
    if x is None or y is None or np.ptp(x) == 0 or np.ptp(y) == 0:
        return None
    with np.errstate(invalid="ignore", divide="ignore"):
        value = float(np.corrcoef(x, y)[0, 1])
    return value if math.isfinite(value) else None


def _top(degrees, k):
    count = min(k, degrees.size)
    boundary = np.partition(degrees, degrees.size - count)[-count]
    # Only sort the chosen nodes. Break ties by ascending vertex ID.
    head = np.flatnonzero(degrees > boundary)
    rest = np.flatnonzero(degrees == boundary)[:count - len(head)]
    ids = np.concatenate((head, rest))
    return ids[np.argsort(-degrees[ids], kind="stable")]


def stationary(a, *, teleport=1e-6, tolerance=1e-12, maxiter=256):
    """Uniform row-choice baseline with uniform resets for vertices without exits."""
    if not 0 < teleport < 1 or maxiter < 1 or tolerance <= 0:
        raise ValueError("Invalid walk parameters")
    n = a.shape[0]
    k = np.diff(a.indptr)
    inverse = np.divide(1.0, k, out=np.zeros(n), where=k > 0)
    dangling = k == 0
    p = np.full(n, 1 / n)
    transposed = a.transpose()
    for iteration in range(1, maxiter + 1):
        nxt = (1 - teleport) * (transposed @ (p * inverse) + p[dangling].sum() / n) + teleport / n
        delta = float(np.abs(nxt - p).sum())
        if delta < tolerance:
            return nxt, iteration, delta
        p = nxt
    return None, iteration, delta


def _measure(s, tables, warnings, kmin, top_k, seed):
    a, w = s.adjacency, s.field
    n, m = a.shape[0], a.nnz
    outdeg = np.diff(a.indptr).astype(np.int64)
    indeg = np.bincount(a.indices, minlength=n)
    loops = int(a.diagonal().sum())
    mutual = a.multiply(a.transpose()).nnz - loops
    weak, labels = sparse.csgraph.connected_components(a, directed=True, connection="weak")
    largest = int(np.bincount(labels).max())
    tail = outdeg[outdeg >= kmin]
    divisor = np.log(tail / kmin).sum()
    alpha = float(1 + len(tail) / divisor) if len(tail) >= 2 and divisor > 0 else None
    p, steps, delta = stationary(a, maxiter=min(256, max(4, 64_000_000 // max(1, n + m))))
    if p is None:
        warnings.append(f"{s.path.name}: baseline mass failed to converge within {steps} iterations")
    file = s.path.name
    identity = {"file": file, "tick": s.clocks["tick"]}
    summary = dict(file=file, **s.clocks, n_nodes=n, directed_arc_count=int(m),
                   self_loops=loops, reciprocal_pairs=int(mutual // 2),
                   reciprocity=float(mutual / (m - loops)) if m > loops else None,
                   active_vertices=int(np.count_nonzero(outdeg + indeg)), weak_components=int(weak),
                   largest_component=largest, mean_out_degree=float(outdeg.mean()),
                   median_out_degree=float(np.median(outdeg)), max_out_degree=int(outdeg.max()),
                   degree_gini=gini(outdeg), in_degree_gini=gini(indeg),
                   legacy_shifted_gini=gini(outdeg - outdeg.min()),
                   kmin=kmin, tail_size=int(tail.size), continuous_alpha=alpha,
                   w_mean=None if w is None else float(w.mean()),
                   w_std=None if w is None else float(w.std()), corr_outdeg_W=_corr(outdeg, w),
                   territory_count=len(s.masses) if s.clocks["has_adc"] else None,
                   stationary_gini=gini(p) if p is not None else None,
                   walk_iterations=steps, walk_l1_change=delta)
    total = sum(s.masses.values())
    props = np.array([m / total for m in s.masses.values() if m > 0])
    props = props[props > 0]
    summary.update(territory_total_mass=total if s.clocks["has_adc"] else None,
                   territory_entropy_bits=float(-(props * np.log2(props)).sum()) if total else None,
                   largest_territory_share=float(props.max()) if total else None)
    geometry, cells = projection(s, labels, p, identity, tables, warnings, seed)
    summary.update(geometry)
    if w is not None and "active_threshold" in s.clocks and not loops and mutual==m:
        # Read each stored pair once. Use float64 products, matching ActiveIndex.
        active=0
        for i in range(n):
            js=a.indices[a.indptr[i]:a.indptr[i+1]]
            active+=int(np.count_nonzero(w[i]*w[js[js>i]]>s.clocks["active_threshold"]))
        summary["field_active_pairs"]=active
        summary["inactive_pairs"]=int(mutual//2)-active
    tables["snapshots"].append(summary)
    for rank, i in enumerate(_top(outdeg, top_k), start=1):
        tables["hubs"].append(dict(**identity, rank=rank, vertex=int(i),
                                   in_degree=int(indeg[i]), out_degree=int(outdeg[i]),
                                   grid_x=int(cells[i][0]) if i in cells else None,
                                   grid_y=int(cells[i][1]) if i in cells else None,
                                   W=None if w is None else float(w[i]),
                                   stationary_mass=None if p is None else float(p[i])))
    for degree, count in zip(*np.unique(outdeg, return_counts=True)):
        tables["out_degrees"].append(dict(**identity, degree=int(degree), vertices=int(count)))
    for tid, mass in sorted(s.masses.items()):
        tables["territories"].append(dict(**identity, territory=tid, channel_key=s.keys[tid], mass=mass,
                                          share=mass / total if total else None))


def _drift(a, b, top_k):
    aa, bb = a.adjacency, b.adjacency
    shared = int(aa.multiply(bb).nnz)
    union = int(aa.nnz + bb.nnz - shared)
    weight_delta = None
    if a.field is not None and b.field is not None:
        weight_delta = float(np.abs(b.field - a.field).mean())
    ma, mb = a.masses, b.masses
    za, zb = sum(ma.values()), sum(mb.values())
    ha, hb = (set(_top(np.diff(matrix.indptr), top_k)) for matrix in (aa, bb))
    stability = hellinger = None
    if za and zb:
        ids = sorted(ma.keys() | mb.keys())
        pa = np.array([ma.get(t, 0) / za for t in ids])
        pb = np.array([mb.get(t, 0) / zb for t in ids])
        stability = max(0.0, 1 - 0.5 * float(np.abs(pa - pb).sum()))
        hellinger = float(np.sqrt(0.5 * ((np.sqrt(pa) - np.sqrt(pb)) ** 2).sum()))
    return dict(file_from=a.path.name, file_to=b.path.name, tick_from=a.clocks["tick"],
                tick_to=b.clocks["tick"], retained_arcs=shared,
                added_arcs=int(bb.nnz - shared), lost_arcs=int(aa.nnz - shared),
                edge_jaccard=float(shared / union) if union else 1.0,
                mean_abs_w_delta=weight_delta, territory_distribution_stability=stability,
                territory_hellinger=hellinger, hub_count=len(ha), hub_jaccard=len(ha & hb) / len(ha | hb),
                outdegree_correlation=_corr(np.diff(aa.indptr), np.diff(bb.indptr)))


def analyze(path, *, seed=0, kmin=5, top_k=20):
    """Analyze one snapshot or a flat series. Structural results are deterministic."""
    if type(kmin) is not int or kmin < 1 or type(top_k) is not int or not 1 <= top_k <= 1000:
        raise ValueError("kmin must be positive and top_k in [1, 1000]")
    paths = _paths(Path(path))
    tables = {k: [] for k in ("snapshots", "hubs", "out_degrees", "territories", "drift", "projection")}
    warnings, prev = [], None
    for f in paths:
        s = load_snapshot(f)
        _measure(s, tables, warnings, kmin, top_k, seed)
        if prev is not None:
            before, after = prev.clocks, s.clocks
            if (any(before[k] != after[k] for k in ("layout", "germ_sha256", "branch_id"))
                    or prev.adjacency.shape != s.adjacency.shape
                    or before["tick"] is None or after["tick"] is None
                    or before["tick"] >= after["tick"]
                    or (before["sequence"] is not None and before["sequence"] >= after["sequence"])):
                warnings.append(f"{prev.path.name} to {s.path.name}: no aligned forward series, skipped drift")
            else:
                tables["drift"].append(_drift(prev, s, top_k))
        prev = s
    if tables["drift"]:
        warnings.append("Drift compares equal row IDs. Confirm persistent indexing and run identity before inferring rewiring.")
    if any(row["layout"] == "engram-v2" for row in tables["snapshots"]):
        warnings.append("Engram tick means completed_tick. Checked selected topology, W and ADC records only.")
    rows = tables["snapshots"]
    return {"metrics": {"snapshots": len(rows), "drift_pairs": len(tables["drift"]),
                        "min_nodes": min(r["n_nodes"] for r in rows),
                        "max_nodes": max(r["n_nodes"] for r in rows),
                        "min_arcs": min(r["directed_arc_count"] for r in rows),
                        "max_arcs": max(r["directed_arc_count"] for r in rows)},
            "tables": {k: v for k, v in tables.items() if v},
            "warnings": warnings, "inputs": [str(p) for p in paths]}
