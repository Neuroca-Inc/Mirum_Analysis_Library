"""Miniature exact cases and public-source regression hooks for detached CSR analysis."""
from contextlib import nullcontext
import csv
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import numpy as np

from mirum_analysis import graph, graph_hdf


class TestGraph(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def save(self, name, ptr, idx, **extra):
        p = self.root / name
        data = dict(row_ptr=ptr, col_idx=idx, **extra)
        if p.suffix == ".npz":
            np.savez_compressed(p, **data)
        else:
            p.write_text(json.dumps(data), encoding="utf-8")
        return p

    def test_empty_and_singleton_graphs(self):
        p = self.save("state_1.json", [0, 0], [], W=[1])
        self.save("state_2.json", [0, 0], [], territories=[])
        a = graph.analyze(self.root)
        json.dumps(a, allow_nan=False)
        first, last = a["tables"]["snapshots"]
        self.assertEqual(first["weak_components"], 1)
        self.assertEqual(first["degree_gini"], 0)
        self.assertIsNone(first["corr_outdeg_W"])
        self.assertEqual(a["tables"]["hubs"][0]["stationary_mass"], 1)
        self.assertEqual(a["tables"]["drift"][0]["edge_jaccard"], 1)
        self.assertIsNone(first["territory_count"])
        self.assertEqual(last["territory_count"], 0)
        self.assertEqual(a["inputs"][0], str(p))

    def test_numeric_order_match_by_id_and_hubs(self):
        self.save("state_10.json", [0, 1, 3, 3], [1, 2, 0], W=[2, 1, 0],
                  territories=[{"id": 3, "mass": 3}, {"id": 1, "mass": 1}])
        self.save("state_2.json", [0, 2, 3, 3], [2, 1, 0], W=[1, 1, 1],
                  territories=[{"id": 1, "mass": 1}, {"id": 2, "mass": 3}])
        report = graph.analyze(self.root, top_k=1)["tables"]
        first = report["snapshots"][0]
        self.assertEqual(first["tick"], 2)
        self.assertAlmostEqual(first["degree_gini"], 4 / 9)
        self.assertEqual(first["reciprocal_pairs"], 1)
        self.assertEqual(first["reciprocity"], 2 / 3)
        self.assertEqual(first["largest_territory_share"], .75)
        d = report["drift"][0]
        self.assertEqual(d["hub_jaccard"], 0)
        self.assertEqual(d["edge_jaccard"], .5)
        self.assertEqual(d["mean_abs_w_delta"], 2 / 3)
        self.assertEqual(d["territory_distribution_stability"], .25)
        self.assertAlmostEqual(d["territory_hellinger"], .75 ** .5)

    def test_npz_detached_no_artificial_timeline(self):
        p = self.save("seed1.npz", [0, 2, 3], [1, 0, 0], node_field_W=[2., 3.])
        self.save("seed2.npz", [0, 1, 2], [1, 0])
        digest = hashlib.sha256(p.read_bytes()).hexdigest()
        result = graph.analyze(self.root)
        self.assertEqual(result["metrics"]["drift_pairs"], 0)
        self.assertIn("skipped drift", result["warnings"][0])
        s = result["tables"]["snapshots"][0]
        self.assertEqual(s["self_loops"], 1)
        self.assertEqual(s["reciprocity"], 1)
        self.assertIsNone(s["tick"])
        self.assertAlmostEqual(s["degree_gini"], 1 / 6)
        self.assertAlmostEqual(s["legacy_shifted_gini"], .5)
        self.assertEqual(hashlib.sha256(p.read_bytes()).hexdigest(), digest)

    def test_projection_and_disconnected_support(self):
        # Path on five vertices and one isolate. The normalized Laplacian
        # eigenvalues of the path are 1 - cos(pi * k / 4), k = 0,...,4.
        p = self.save("state_3.npz", [0, 1, 3, 5, 7, 8, 8], [1, 0, 2, 1, 3, 2, 4, 3])
        out = graph.analyze(p, seed=725)["tables"]
        r = out["snapshots"][0]
        self.assertEqual(r["weak_components"], 2)
        self.assertEqual(r["geometry_n"], 5)
        self.assertEqual(r["geometry_status"], "ok")
        self.assertAlmostEqual(r["lambda_2"], 1 - 2 ** -.5)
        self.assertAlmostEqual(r["lambda_3"], 1)
        self.assertEqual(sum(c["vertices"] for c in out["projection"]), 5)
        self.assertIsNone(out["hubs"][-1]["grid_y"])

    def test_bad_csr_rejected(self):
        bad = [
            ([0, 1, 2], [0, 2], {}), ([0, 1, 1], [0.5], {}),
            ([1, 1], [0], {}), ([0, 1, 0], [], {}), ([0, 1], [], {}),
            ([0, 2], [0, 0], {}), ([0, 0], [], {"W": [None]}),
            ([0, 1], [0], {"W": [float("inf")]}), ([0, 1], [0], {"N": 2}),
            ([0, 1], [0], {"tick": 4}), ([0, 1], [0], {"territories": [{"id": 1, "mass": -1}]})
        ]
        for ptr, cols, args in bad:
            with self.subTest(ptr=ptr, cols=cols, args=args), self.assertRaises(ValueError):
                graph.analyze(self.save("state_2.json", ptr, cols, **args))
        obj = np.array([object()])
        with self.assertRaises(ValueError):
            graph.analyze(self.save("state_2.npz", [0, 1], [0], W=obj))

    def test_v2_projection_boundaries_and_checksums(self):
        h = FakeH5()
        p = self.root / "mirum.engram.bmain.s000001.t000000000100.h5"
        p.touch()
        with patch.object(graph_hdf, "_open", side_effect=lambda f: nullcontext(h)):
            s = graph.analyze(p)["tables"]["snapshots"][0]
            self.assertEqual((s["tick"], s["next_tick"]), (99, 100))
            self.assertEqual(s["territory_total_mass"], 7)
            h.datasets["entity/sparse_topology/arrays/a00000001"][0] ^= 1
            with self.assertRaisesRegex(ValueError, "checksum"):
                graph.analyze(p)


class FakeH5:
    """Minimal public-codec fixture. Never materializes a restorable entity."""
    backend = "in-memory"

    def __init__(self):
        self.datasets = {}
        self.attrs = {}
        b = graph_hdf.BOUNDARY
        self.attrs["", "schema"] = "vdm.full_entity_engram.v2"
        self.attrs["", "boundary"] = b
        self.put("boundary_json", dict(completed_tick=99, next_tick=100, sequence=1,
                                       branch_id="main", boundary=b))
        germ = {"schema": "vdm.germ.v1"}
        self.attrs["", "germ_sha256"] = self.put("germ_json", germ)
        self.put("germ_json", dict(germ, germ_sha256=self.attrs["", "germ_sha256"]))
        self.owner("sparse_topology", dict(N=2), [("row_ptr", [0, 1, 2]), ("col_idx", [1, 0])])
        self.owner("neural_substrate", {}, [("W", [.3, .4])])
        t = dict(type="dict", items=[["id", 5], ["mass", dict(type="f64", hex=float(7).hex())],
                                     ["key", dict(type="tuple", items=["heat", 0])]])
        adc = dict(type="dict", items=[["territories", dict(type="list", items=[t])]])
        self.owner("adc_and_announcements", dict(adc=adc), [])

    def put(self, key, value):
        raw = value if isinstance(value, bytes) else json.dumps(
            value, sort_keys=True, separators=(",", ":")).encode()
        self.datasets[key] = np.frombuffer(raw, dtype=np.uint8).copy()
        return hashlib.sha256(raw).hexdigest()

    def owner(self, name, fields, arrays):
        base = "entity/" + name
        for i, (key, values) in enumerate(arrays):
            a, k = np.array(values), f"a{i:08d}"
            path = base + "/arrays/" + k
            digest = self.put(path, a.tobytes())
            self.attrs[path, "sha256"] = digest
            fields[key] = dict(type="ndarray", dataset=k, shape=list(a.shape),
                               dtype=a.dtype.str, sha256=digest)
        self.attrs[base, "descriptor_sha256"] = self.put(base + "/descriptor", dict(
            type="dict", items=list(fields.items())))

    def has(self, name):
        return name == "entity"

    def attr(self, key, name):
        return self.attrs.get((key, name))

    def data(self, key):
        return self.datasets[key]


# Set these explicit directories to enable checks against original archives.
if "MIRUM_GRAPH_RC" in os.environ:
    class ReferenceEngrams(unittest.TestCase):
        def test_structural_history(self):
            root = Path(os.environ["MIRUM_GRAPH_RC"]).resolve()
            uri = (root / "engram_custody.sqlite3").as_uri() + "?mode=ro&immutable=1"
            conn = sqlite3.connect(uri, uri=True)
            self.addCleanup(conn.close)
            rows = conn.execute("select * from structural_history")
            history = {s["sequence"]: s for s in (json.loads(r[-1]) for r in rows)}
            result = graph.analyze(root)["tables"]["snapshots"]
            self.assertEqual(len(result), 10)
            for row in result:
                old = history[row["sequence"]]
                digest = hashlib.sha256((root / row["file"]).read_bytes()).hexdigest()
                self.assertEqual(old["engram_sha256"], digest)
                for key, ref in [("n_nodes", "N"), ("directed_arc_count", "directed_arc_count"),
                                 ("tick", "completed_tick"), ("next_tick", "next_tick"),
                                 ("mean_out_degree", "mean_out_degree"),
                                 ("active_vertices", "active_vertex_count")]:
                    self.assertEqual(row[key], old[ref])
                self.assertAlmostEqual(old["degree_gini"], row["degree_gini"], places=14)


if "MIRUM_GRAPH_AURA" in os.environ:
    class ReferenceAura(unittest.TestCase):
        def test_reference_csv(self):
            base = Path(os.environ["MIRUM_GRAPH_AURA"])
            out = graph.analyze(base / "Aura_run_20260222_083552")["tables"]
            root = base / "aura_analysis_bundle/tables"
            path = root / "h5_engram_analysis/h5_drift_summary.csv"
            with path.open(encoding="utf-8") as f:
                drift = list(csv.DictReader(f))
            self.assertEqual(len(out["drift"]), len(drift))
            for now, old in zip(out["drift"], drift):
                for field in ("edge_jaccard", "territory_distribution_stability"):
                    self.assertAlmostEqual(now[field], float(old[field]), places=14)
                self.assertAlmostEqual(now["mean_abs_w_delta"], float(old["mean_abs_w_delta"]), places=8)
            path = root / "connectome_geom_tables/connectome_geometry_summary_across_snapshots.csv"
            with path.open(encoding="utf-8") as f:
                expected = list(csv.DictReader(f))
            self.assertEqual(len(expected), len(out["snapshots"]))
            for now, old in zip(out["snapshots"], expected):
                self.assertAlmostEqual(now["degree_gini"], float(old["gini_out_degree"]), places=14)
                self.assertAlmostEqual(now["stationary_gini"], float(old["gini_pi_stationary"]), places=13)
                for i, val in enumerate(old["spectral_eigvals_smallest"].split(",")[1:], 2):
                    self.assertAlmostEqual(now[f"lambda_{i}"], float(val), delta=1e-5)
