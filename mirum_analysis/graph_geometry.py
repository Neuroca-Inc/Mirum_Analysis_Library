"""Offline bounded normalized-Laplacian projection of a detached CSR."""
import numpy as np
from scipy import sparse


def projection(snapshot, labels, mass, identity, tables, warnings, seed):
    """Project the largest weak component, preserving original vertex IDs."""
    a, field = snapshot.adjacency, snapshot.field
    component = np.flatnonzero(labels == np.bincount(labels).argmax())
    n = component.size
    metadata = dict(geometry_n=int(n), geometry_status="too_small", geometry_weighting=None,
                    lambda_2=None, lambda_3=None, lambda_4=None, projection_mass=None,
                    occupied_cells=None)
    if n < 5:
        return metadata, {}
    if a.nnz > 500_000 or a.shape[0] > 25_000:
        warnings.append(f"{snapshot.path.name}: skipped spectral grid above sparse eigensolver budget")
        metadata["geometry_status"] = "above_budget"
        return metadata, {}
    b = a[component][:, component].astype(float)
    # The historical projection treats W as a row multiplier. W is physically
    # a per-node field. Keep this modeling convention scoped to the projection.
    if field is not None and np.all(field[component] > 0):
        b = sparse.diags(field[component]) @ b
        metadata["geometry_weighting"] = "positive_row_W"
    else:
        metadata["geometry_weighting"] = "unit_arcs"
    sym = (b + b.T) * 0.5
    inv = sparse.diags(1 / np.sqrt(np.asarray(sym.sum(axis=1)).ravel()))
    lap = sparse.eye(n, format="csr") - inv @ sym @ inv
    try:
        vals, vectors = sparse.linalg.eigsh(lap, k=4, which="SA", tol=1e-8, maxiter=128,
                                            v0=np.random.default_rng(seed).normal(size=n))
    except sparse.linalg.ArpackError:
        warnings.append(f"{snapshot.path.name}: spectral projection failed to converge")
        metadata["geometry_status"] = "no_convergence"
        return metadata, {}
    order = np.argsort(vals)
    vals, vectors = vals[order], vectors[:, order]
    metadata.update(lambda_2=float(vals[1]), lambda_3=float(vals[2]), lambda_4=float(vals[3]))
    if np.min(np.diff(vals[1:])) < 1e-7:
        metadata["geometry_status"] = "degenerate_axes"
        warnings.append(f"{snapshot.path.name}: nonunique spectral axes, skipped grid")
        return metadata, {}
    xy = vectors[:, 1:3]
    xy *= np.sign(xy[np.abs(xy).argmax(axis=0), np.arange(2)])
    span = np.ptp(xy, axis=0)
    rel = (xy - xy.min(axis=0) + 0.02 * span) / (1.04 * span)
    ij = np.clip((32 * rel).astype(int), 0, 31)
    bins = ij[:, 1] * 32 + ij[:, 0]
    counts = np.bincount(bins, minlength=1024)
    density = None
    if mass is not None:
        density = np.bincount(bins, weights=mass[component], minlength=1024)
        metadata["projection_mass"] = float(density.sum())
    metadata.update(geometry_status="ok", occupied_cells=int(np.count_nonzero(counts)))
    for cell in np.flatnonzero(counts):
        tables["projection"].append(dict(**identity, x=int(cell % 32), y=int(cell // 32),
                                         vertices=int(counts[cell]),
                                         stationary_mass=None if density is None else float(density[cell])))
    return metadata, dict(zip(component, ij))
