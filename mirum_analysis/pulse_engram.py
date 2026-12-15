"""Responsivity at a trusted pulse-bearing full-entity checkpoint, without restore."""
import json
import re

import numpy as np

from .nexus_paths import check_identity
from .graph_hdf import BOUNDARY, _bytes, _canonical, _descriptor, _digest, _open
from .pulse import _count, _report, _require, _sequence, responsivity


def _state(path):
    with _open(path) as h:
        _require(h.attr("", "schema") == "vdm.full_entity_engram.v2" and
                 h.attr("", "boundary") == BOUNDARY, "expected a full-entity v2 Engram")
        germ = json.loads(_bytes(h, "germ_json"))
        germ_id = germ.pop("germ_sha256")
        _require(germ_id == h.attr("", "germ_sha256") == _digest(_canonical(germ)),
                 "germ checksum mismatch")
        cfg = germ["initial_configuration"]
        boundary = json.loads(_bytes(h, "boundary_json"))
        check_identity(path.name, dict(germ, germ_sha256=germ_id), boundary)
        topology = _descriptor(h, "sparse_topology")
        neural = _descriptor(h, "neural_substrate")
        _require(isinstance(neural.get("pulse"), dict) and neural["pulse"].get("type") == "bytes",
                 "missing a pulse owner in the checkpoint")
        item = neural["pulse"]["value"]
        _require(re.fullmatch(r"a[0-9]{8}", item["dataset"]) and item["dtype"] == "|u1",
                 "invalid pulse byte descriptor")
        key = "entity/neural_substrate/arrays/" + item["dataset"]
        raw = _bytes(h, key)
        digest = _digest(raw)
        _require(item["shape"] == [len(raw)] and digest == h.attr(key, "sha256") == item["sha256"]
                 == topology["pulse_v1_sha256"], "pulse checksum or topology binding mismatch")
        data = json.loads(raw)
    state = data["values"]
    n, seed = _count(cfg["N"]), _count(cfg["seed"])
    version = _count(data["version"])
    _require(version in (1, 2, 3, 4) and n == state["n"] == topology["N"] and n > 0
             and cfg["walkers"] == state["cap"], "mismatched pulse configuration")
    _require(all(state[k] == v for k, v in cfg.get("pulse", {}).items()), "pulse germ mismatch")
    tick = _count(boundary["next_tick"])
    _require(boundary["boundary"] == BOUNDARY and tick == boundary["completed_tick"] + 1
             == state["last_tick"] + 1, "mismatched checkpoint boundary")
    _require(boundary["branch_id"] and isinstance(boundary["branch_id"], str), "invalid branch")
    if version == 4:
        seq = _sequence(data["seq"])
        _require(data["cursors"] == [seq, seq], "unfinished pulse fold")
    tau = np.asarray(state["tau"], dtype=float)
    theta = np.asarray(state["threshold"], dtype=float)
    _require(tau.shape == theta.shape == (n,) and np.all((tau >= 15) & (tau <= 25))
             and np.all((theta >= .018) & (theta <= .045)), "invalid tau or threshold vector")
    rng = np.random.default_rng([seed, 38023])
    tau0 = rng.normal(20., np.sqrt(2.), n).clip(15., 25.)
    theta0 = (.003 * rng.normal(10., np.sqrt(2.), n)).clip(.018, .045)
    if version >= 3:
        _require(np.array_equal(state["unit"], theta0), "birth charge mismatch")
    if state.get("rate", 0.) == 0:
        _require(np.array_equal(theta, theta0), "fixed threshold changed")
    if state["eta"] == 0:
        _require(np.array_equal(tau, tau0), "fixed integration time changed")
    row = dict(updates=tick, cells=n, seed=seed, germ_sha256=germ_id, branch=boundary["branch_id"],
               pulse_sha256=digest, pulse_version=version, moved_tau=int(np.count_nonzero(tau != tau0)),
               moved_threshold=int(np.count_nonzero(theta != theta0)))
    return row, responsivity(theta0, tau0, theta, tau)


def read_checkpoints(paths):
    states, responses = [], []
    keys = set()
    times = set()
    for path in paths:
        state, rows = _state(path)
        keys.add((state["germ_sha256"], state["pulse_version"], state["branch"]))
        _require(len(keys) == 1 and state["updates"] not in times,
                 "select one germ, pulse version and branch with unique checkpoints")
        times.add(state["updates"])
        states.append(state)
        responses.extend(dict(updates=state["updates"], **row) for row in rows)
    states.sort(key=lambda row: row["updates"])
    responses.sort(key=lambda row: (row["updates"], row["gap"]))
    final = states[-1]
    metrics = dict(checkpoints=len(states), final_updates=final["updates"], cells=final["cells"],
                   moved_tau=final["moved_tau"], moved_threshold=final["moved_threshold"])
    return _report(metrics, {"pulse_checkpoints": states, "responsivity": responses},
                   ["Frozen parameters at rest with a seeded birth reference. "
                    "Checks cover germ, pulse data and binding to the topology descriptor."], paths)
