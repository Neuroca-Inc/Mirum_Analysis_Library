"""Read just the physical topology/field projection from trusted HDF5 snapshots.

h5py is preferred. A narrow read-only adapter covers 64-bit Linux installations
with system HDF5 1.10–1.14 and no h5py. Neither path restores a runtime.
"""
from __future__ import annotations

from contextlib import ExitStack, contextmanager
import hashlib
import json
import re
import sys

from pathlib import Path
import numpy as np

from .nexus_paths import check_identity

MAX_BYTES = 256 << 20
BOUNDARY = "PRE_INGEST_AFTER_COMPLETED_TICK"


def _check(assertion, message):
    if not assertion:
        raise ValueError(message)


class _PythonH5:
    backend = "h5py"

    def __init__(self, root, api):
        self.root, self.api = root, api

    def _node(self, key):
        obj = self.root
        for part in key.split("/") if key else []:
            _check(isinstance(obj.get(part, getlink=True), self.api.HardLink),
                   f"Expected a local hard link to {key}")
            obj = obj[part]
        return obj

    def has(self, key):
        return key in self.root

    def attr(self, key, name):
        val = self._node(key).attrs.get(name)
        return val.decode("utf-8") if isinstance(val, bytes) else val

    def data(self, key):
        ds = self._node(key)
        _check(isinstance(ds, self.api.Dataset) and not ds.is_virtual and not ds.external,
               f"Expected local data for {key}")
        _check(ds.ndim <= 1 and ds.size * ds.dtype.itemsize <= MAX_BYTES,
               f"Oversize dataset or unexpected rank at {key}")
        _check(ds.dtype.kind in "iuf" or (ds.ndim == 0 and self.api.check_string_dtype(ds.dtype)),
               f"Unexpected dataset type at {key}")
        creation = ds.id.get_create_plist()
        _check(all(creation.get_filter(i)[0] in range(1, 7) for i in range(creation.get_nfilters())),
               "Expected built-in HDF5 filters")
        return ds[()]


@contextmanager
def _open(path):
    try:
        import h5py
    except ImportError:
        with _system_file(path) as reader:
            yield reader
    else:
        with h5py.File(path, "r") as root:
            yield _PythonH5(root, h5py)


def _bytes(h, key):
    v = h.data(key)
    _check(isinstance(v, np.ndarray) and v.ndim == 1 and v.dtype == np.uint8,
           f"Expected byte vector at {key}")
    return v.tobytes()


def _canonical(obj):
    return json.dumps(obj, sort_keys=True, ensure_ascii=False, allow_nan=False,
                      separators=(",", ":")).encode("utf-8")


def _digest(blob):
    return hashlib.sha256(blob).hexdigest()


def _descriptor(h, name):
    group = "entity/" + name
    raw = _bytes(h, group + "/descriptor")
    _check(_digest(raw) == h.attr(group, "descriptor_sha256"), f"Bad {name} descriptor digest")
    obj = json.loads(raw)
    _check(_canonical(obj) == raw and obj["type"] == "dict", f"Invalid {name} descriptor")
    values = dict(obj["items"])
    _check(len(values) == len(obj["items"]), f"Repeated {name} key")
    return values


def _adc(h):
    owner = _descriptor(h, "adc_and_announcements")
    adc = owner["adc"]
    _check(adc["type"] == "dict", "Invalid ADC owner")
    territories = dict(adc["items"])["territories"]
    _check(territories["type"] == "list", "Expected an ADC territory list")
    rows = []
    for obj in territories["items"]:
        _check(obj["type"] == "dict", "Invalid territory descriptor")
        t = dict(obj["items"])
        mass = t["mass"]
        if isinstance(mass, dict):
            _check(mass["type"] == "f64", "Expected scalar ADC mass")
            mass = float.fromhex(mass["hex"])
        _check(t["key"]["type"] == "tuple", "Expected ADC territory key")
        rows.append({"id": t["id"], "key": t["key"]["items"], "mass": mass})
    return rows


def _owner(h, name, fields):
    group = "entity/" + name
    values = _descriptor(h, name)
    result = {}
    for field in fields:
        item = values[field]
        _check(item["type"] == "ndarray" and re.fullmatch("a[0-9]{8}", item["dataset"]),
               f"Expected array for {field}")
        path = group + "/arrays/" + item["dataset"]
        raw = _bytes(h, path)
        _check(_digest(raw) == item["sha256"] == h.attr(path, "sha256"),
               f"Failed checksum for {field}")
        _check(re.fullmatch(r"[<>|][iuf][1248]", item["dtype"]), f"Unsupported dtype at {field}")
        arr = np.frombuffer(raw, dtype=np.dtype(item["dtype"]))
        _check(item["shape"] == [arr.size], f"Bad array size for {field}")
        result[field] = arr
    if "row_ptr" in result:
        _check(values["N"] == len(result["row_ptr"]) - 1, "Sparse topology N disagrees with CSR")
    return result


def read_hdf(path):
    """Return detached arrays and actual boundary clocks, independent of filenames."""
    with _open(path) as h:
        if h.has("entity"):
            _check(h.attr("", "schema") == "vdm.full_entity_engram.v2" and
                   h.attr("", "boundary") == BOUNDARY, "Unsupported Engram schema or boundary")
            boundary = json.loads(_bytes(h, "boundary_json"))
            germ = json.loads(_bytes(h, "germ_json"))
            check_identity(Path(path).name, germ, boundary)
            fingerprint = germ.pop("germ_sha256")
            _check(fingerprint == h.attr("", "germ_sha256") == _digest(_canonical(germ)),
                   "Inconsistent Germ fingerprint")
            completed, nxt = boundary["completed_tick"], boundary["next_tick"]
            _check(type(completed) is int and type(nxt) is int and nxt == completed + 1 and
                   nxt >= 0 and boundary["boundary"] == BOUNDARY and
                   type(boundary["sequence"]) is int and boundary["sequence"] >= 0 and
                   isinstance(boundary["branch_id"], str) and boundary["branch_id"],
                   "Invalid completed-tick boundary")
            params = _descriptor(h, 'sparse_topology').get('params', {})
            items = dict(params.get('items', [])) if isinstance(params, dict) else {}
            threshold = items.get('threshold')
            limit = None
            if items.get('structural_mode') == 'persistent' and isinstance(threshold, dict) and threshold.get('type') == 'f64':
                limit = float.fromhex(threshold['hex'])
                _check(np.isfinite(limit) and limit >= 0, 'Invalid active edge threshold')
            return {"active_threshold": limit, **_owner(h, "sparse_topology", ("row_ptr", "col_idx")),
                    **_owner(h, "neural_substrate", ("W",)), "layout": "engram-v2", "backend": h.backend,
                    "territories": _adc(h),
                    "tick": completed, "next_tick": nxt, "germ_sha256": fingerprint,
                    "branch_id": boundary["branch_id"], "sequence": boundary["sequence"]}
        _check(h.has("sparse"), "Expected legacy sparse/ datasets or v2 entity/")
        d = {k: h.data("sparse/" + k) for k in ("row_ptr", "col_idx", "W")}
        n = h.attr("", "N")
        _check(n is None or n == len(d["row_ptr"]) - 1, "Legacy N disagrees with CSR")
        if h.has("adc_json"):
            adc = h.data("adc_json")
            if isinstance(adc, np.ndarray) and adc.dtype == np.uint8:
                adc = adc.tobytes()
            d["territories"] = json.loads(adc).get("territories", [])
        return dict(d, layout="legacy-h5", backend=h.backend)


# Linux HDF5 C ABI. Use only the read calls below, with typed arguments and
# explicit handle lifetimes. All data buffers use the dataset's own datatype.
@contextmanager
def _system_file(path):
    import ctypes as c
    import ctypes.util
    import os
    message = "HDF5 input needs h5py. Install it in the active Python environment."
    if sys.platform != "linux" or c.sizeof(c.c_void_p) != 8:
        raise ImportError(message)
    name = ctypes.util.find_library("hdf5_serial") or ctypes.util.find_library("hdf5")
    if not name:
        raise ImportError(message)
    lib = c.CDLL(name)
    I, H, S, P, U = c.c_int, c.c_int64, c.c_char_p, c.c_void_p, c.c_uint

    def call(symbol, result, args, *values):
        fn = getattr(lib, "H5" + symbol)
        fn.argtypes, fn.restype = args, result
        value = fn(*values)
        _check(value >= 0, f"HDF5 {symbol} failed while reading {path.name}")
        return value

    major, minor, patch = U(), U(), U()
    call("get_libversion", I, [P, P, P], c.byref(major), c.byref(minor), c.byref(patch))
    if major.value != 1 or minor.value not in (10, 12, 14):
        raise ImportError(message)

    def handle(stack, close, symbol, args, *values):
        ident = call(symbol, H, args, *values)
        stack.callback(call, close, I, [H], ident)
        return ident

    class Reader:
        backend = f"libhdf5-{major.value}.{minor.value}.{patch.value}"

        def has(self, key):
            return bool(call("Lexists", I, [H, S, H], root, key.encode(), 0))

        def local(self, key):
            # Both versions of H5L_info begin with the (int) link type.
            symbol = "Lget_info2" if minor.value >= 12 else "Lget_info"
            info = (c.c_int64 * 32)()
            prefix = b""
            for part in key.split("/") if key else []:
                prefix += b"/" + part.encode()
                call(symbol, I, [H, S, P, H], root, prefix, info, 0)
                _check(I.from_buffer(info).value == 0, f"Nonlocal HDF5 link at {key}")
            return key.encode() or b"."

        def attr(self, key, name):
            with ExitStack() as stack:
                obj = self.local(key)
                if not call("Aexists_by_name", I, [H, S, S, H], root, obj, name.encode(), 0):
                    return None
                a = handle(stack, "Aclose", "Aopen_by_name", [H, S, S, H, H],
                           root, obj, name.encode(), 0, 0)
                return self.read(stack, "A", a)

        def data(self, key):
            with ExitStack() as stack:
                ds = handle(stack, "Dclose", "Dopen2", [H, S, H], root, self.local(key), 0)
                props = handle(stack, "Pclose", "Dget_create_plist", [H], ds)
                _check(call("Pget_layout", I, [H], props) in (0, 1, 2)
                       and not call("Pget_external_count", I, [H], props),
                       f"External or virtual HDF5 storage at {key}")
                for i in range(call("Pget_nfilters", I, [H], props)):
                    flags, count, config = U(), c.c_size_t(), U()
                    filter_id = call("Pget_filter2", I, [H, U, P, P, P, c.c_size_t, P, P],
                                     props, i, c.byref(flags), c.byref(count), None,
                                     0, None, c.byref(config))
                    _check(filter_id in range(1, 7), "Expected built-in HDF5 filters")
                return self.read(stack, "D", ds)

        def read(self, stack, kind, obj):
            shape = handle(stack, "Sclose", kind + "get_space", [H], obj)
            rank = call("Sget_simple_extent_ndims", I, [H], shape)
            n = call("Sget_simple_extent_npoints", H, [H], shape)
            dtype = handle(stack, "Tclose", kind + "get_type", [H], obj)
            cls = call("Tget_class", I, [H], dtype)
            width = call("Tget_size", c.c_size_t, [H], dtype)
            _check(rank <= (kind == "D") and 0 < width <= MAX_BYTES and n * width <= MAX_BYTES
                   and (rank == 1 or n == 1), "Unexpected HDF5 size or rank")

            def fetch(dest):
                if kind == "A":
                    call("Aread", I, [H, H, P], obj, dtype, dest)
                else:
                    call("Dread", I, [H, H, H, H, H, P], obj, dtype, 0, 0, 0, dest)

            if cls == 3 and rank == 0:
                if call("Tis_variable_str", I, [H], dtype):
                    ptr = P()
                    fetch(c.byref(ptr))
                    _check(ptr.value, "HDF5 string is empty")
                    stack.callback(call, "free_memory", I, [P], ptr)
                    return c.string_at(ptr).decode("utf-8")
                buf = c.create_string_buffer(width)
                fetch(buf)
                return buf.value.decode("utf-8")
            _check((cls == 0 and width in (1, 2, 4, 8)) or (cls == 1 and width in (4, 8)),
                   "HDF5 field must have integer or floating-point storage")
            order = call("Tget_order", I, [H], dtype)
            _check(order in (0, 1), "Unsupported HDF5 byte order")
            letter = "f" if cls == 1 else "ui"[call("Tget_sign", I, [H], dtype)]
            arr = np.empty(n, dtype=f'{"<>"[order]}{letter}{width}')
            if n:
                fetch(arr.ctypes.data)
            return arr if rank else arr.item()

    with ExitStack() as stack:
        root = handle(stack, "Fclose", "Fopen", [S, U, H], os.fsencode(path), 0, 0)
        yield Reader()
