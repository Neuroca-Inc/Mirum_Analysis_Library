"""Shared-memory boundary between the Mirum tap, Nexus and the journal writer.

Publication performs no disk operations, IPC waits, filesystem queries or
calls into the runtime. Only an explicit flush or close waits for persistence.
Directories belong to one run and are never reused. An existing mapping
remains readable after unlink until its last observer releases it.
"""
from __future__ import annotations

import ctypes as C
from functools import lru_cache
import json
import math
import os
from pathlib import Path
import re
import subprocess
import time

from ._ring_schema import DTYPES, METRICS, SURFACES, TAG, VECTORS
from .mirum_driver import _message_size


STREAMS = tuple(s for s in METRICS if s != "commands")
_ARRAYS = {s: C.c_double * len(names) for s, names in METRICS.items()}
_VECTOR_KEYS = {s: tuple((group, tuple(f"{group}_{i}" for i in range(len(SURFACES))))
                         for group in groups) for s, groups in VECTORS.items()}


def _bin(directory=None):
    return Path(directory or os.environ.get("NEXUS_BIN") or
                (Path(__file__).resolve().parents[1] / "native" / "build")).resolve()


@lru_cache(maxsize=4)
def _lib(directory):
    path = directory / "libnexus-ring.so"
    if not path.is_file():
        raise FileNotFoundError(f"Build the Nexus transport first (make -C native/transport). Missing {path}")
    lib = C.CDLL(str(path))
    handle, raw, num = C.c_void_p, C.c_char_p, C.c_size_t
    for key, result, args in (
        ("abi", C.c_uint64, []), ("error", raw, []),
        ("open", handle, [raw, raw, C.c_uint]), ("close", None, [handle]),
        ("publish", C.c_int, [handle, C.c_int64, raw, num, C.POINTER(C.c_double), C.c_uint]),
        ("send", C.c_int, [handle, raw, num]), ("seal", C.c_int, [handle]),
        ("receive", C.c_int, [handle, C.POINTER(raw), C.POINTER(num)]),
        ("request", C.c_int, [handle]),
        *((name, C.c_uint64, [handle]) for name in ("flushed", "head", "dropped", "capacity", "arena"))
    ):
        function = getattr(lib, "nx_" + key)
        function.argtypes, function.restype = args, result
    if lib.nx_abi() != TAG:
        raise RuntimeError("Incompatible transport build. Rebuild native/transport with the current schema.")
    return lib


def _check(lib, code):
    if code < 0:
        raise RuntimeError(lib.nx_error().decode("utf-8", "replace"))
    return code


def _open(lib, directory, stream, mb=0):
    handle = lib.nx_open(os.fsencode(directory), stream.encode("ascii"), mb)
    if not handle:
        if not mb and not (directory / f"{stream}.ring").exists():
            raise FileNotFoundError(f"No active channel in {directory}")
        raise RuntimeError(lib.nx_error().decode("utf-8", "replace"))
    return handle


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def _batch_rows(pulse, bus, sort_keys):
    """Share the exact wire encoding of the common observation list.

    The native pulse encoder's separators and key order are part of the
    divergence instrument's input. Splice only an unambiguous placeholder
    in a fresh copy of each envelope. Fall back for future nested schemas.
    """
    def native(obj):
        return json.dumps(obj, ensure_ascii=False, sort_keys=sort_keys,
                          allow_nan=sort_keys).encode("utf-8")

    def fill(record, payload):
        envelope = native(dict(record, observations=None))
        marker = b'"observations": null'
        if envelope.count(marker) != 1:
            return native(record)
        start = envelope.index(marker) + len(marker) - len(b"null")
        return b"".join((envelope[:start], payload, envelope[start + 4:]))

    if pulse["observations"] is not bus["observations"]:
        raise ValueError("Expected the same observation list in both journals")
    payload = native(pulse["observations"])
    return fill(pulse, payload), fill(bus, payload)


def _validate(command):
    if not isinstance(command, dict):
        raise ValueError("Expected one command object")
    if command.get("op") == "text":
        _message_size(command.get("text"))
    elif command.get("op") not in ("pause", "resume", "stop"):
        raise ValueError("Unknown Nexus command")


def send(directory, command: dict, *, bin_dir=None) -> bool:
    """Queue one complete control. False indicates busy, full or sealed."""
    _validate(command)
    raw = _json(command)
    lib = _lib(_bin(bin_dir))
    channel = _open(lib, Path(directory), "commands")
    try:
        return bool(_check(lib, lib.nx_send(channel, raw, len(raw))))
    finally:
        lib.nx_close(channel)


def _metrics(name, record, overrides):
    # Never mutate the supplied runtime record. Reserved vector names are
    # expanded in specialization order from the shared schema.
    values = record if isinstance(record, dict) else {}
    if _VECTOR_KEYS[name]:
        for group, keys in _VECTOR_KEYS[name]:
            vector = values.get(group)
            if vector is not None:
                if len(vector) != len(keys):
                    raise ValueError(f"Expected {len(keys)} values for {name}.{group}")
                overrides.update(zip(keys, vector))
    data = _ARRAYS[name]()
    for i, key in enumerate(METRICS[name]):
        v = overrides.get(key, values.get(key))
        data[i] = float(v) if isinstance(v, (int, float)) else math.nan
    return data


class Transport:
    """One publisher. All production rings use a fresh private tmpfs folder."""

    def __init__(self, directory, output, prefix, timestamp, *, size_mb=48, bin_dir=None):
        if type(size_mb) is not int or not 8 <= size_mb <= 4096:
            raise ValueError("size_mb must be an integer from 8 through 4096")
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,199}", prefix):
            raise ValueError("Invalid Germ filename prefix")
        if not re.fullmatch(r"\d{8}T\d{6}Z", timestamp):
            raise ValueError("Expected UTC stamp YYYYMMDDTHHMMSSZ")
        self.directory = Path(directory).absolute()
        self.output = Path(output).resolve()
        self.output.mkdir(parents=True, exist_ok=True)
        self.paths = {s: self.output / f"{prefix}_{s}_{timestamp}.jsonl" for s in STREAMS}
        self.receipt = self.output / f"{prefix}_journal_status_{timestamp}.json"
        self.gaps = self.output / f"{prefix}_journal_gaps_{timestamp}.jsonl"
        self.bin_dir = _bin(bin_dir)
        self.lib = _lib(self.bin_dir)
        self._handles = {}
        self.writer = None
        self._message, self._length = C.c_char_p(), C.c_size_t()
        self.closed = False
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=False)
        try:
            for name in METRICS:
                self._handles[name] = _open(self.lib, self.directory, name, size_mb)
            self._channel = self._handles["commands"]
            self.writer = subprocess.Popen(
                [self.bin_dir / "nexus-writer", self.directory, self.output, prefix, timestamp],
                stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                start_new_session=True)
            if self.writer.stdout.readline(64) != b"ready\n":
                _, err = self.writer.communicate(timeout=5)
                raise RuntimeError(err.decode("utf-8", "replace").strip() or "Journal writer failed to start")
        except BaseException:
            if self.writer and self.writer.poll() is None:
                self.writer.kill()
                self.writer.communicate()
            self._cleanup()
            raise

    def _cleanup(self):
        self.closed = True
        for name, handle in self._handles.items():
            self.lib.nx_close(handle)
            (self.directory / (name + ".ring")).unlink(missing_ok=True)
        self._handles.clear()
        self.directory.rmdir()

    def __enter__(self):
        return self

    def __exit__(self, kind, error, tb):
        try:
            self.close()
        except Exception as exc:
            if error is None:
                raise
            error.add_note(str(exc))

    def publish(self, stream: str, row, tick=None, **metrics):
        """Publish one original JSONL record and a fixed-width numeric summary."""
        if stream == "commands" or stream not in self._handles:
            raise ValueError(f"Unknown or closed stream {stream}")
        if tick is None and isinstance(row, dict):
            tick = row.get("tick", row.get("endo_tick"))
        if isinstance(row, (bytes, str)):
            raw = row.encode("utf-8") if isinstance(row, str) else row
            raw = raw.removesuffix(b"\n").removesuffix(b"\r")
            if not raw or b"\n" in raw or b"\r" in raw:
                raise ValueError("Pass exactly one JSONL record")
        elif stream == "pulses":
            raw = json.dumps(row, ensure_ascii=False, allow_nan=False).encode("utf-8")
        else:
            raw = _json(row)
        self._publish(stream, row, tick, metrics, raw)

    write = publish

    def pulse_batch(self, pulse, bus, *, sort_keys=False, **pulse_metrics):
        """Write the native pulse journal and the corresponding live bus batch."""
        if self.closed or bus["tick"] != pulse["tick"]:
            raise ValueError("Expected an open channel and matching bus and pulse ticks")
        raw, batch = _batch_rows(pulse, bus, sort_keys)
        self._publish("pulses", pulse, pulse["tick"], pulse_metrics, raw)
        self._publish("bus", bus, bus["tick"], {}, batch)

    def _publish(self, stream, row, tick, metrics, raw):
        data = _metrics(stream, row, metrics)
        h = self._handles[stream]
        if not _check(self.lib, self.lib.nx_publish(h, -1 if tick is None else int(tick),
                                                  raw, len(raw), data, len(data))):
            raise BufferError(f"{stream} row requires {len(raw)} bytes, capacity {self.lib.nx_arena(h)}. "
                              "Increase the ring budget for this profile.")

    def command(self):
        """Read one message if ready. Only the input hook consumes commands."""
        if self.closed:
            raise RuntimeError("Message channel is closed")
        if not _check(self.lib, self.lib.nx_receive(self._channel, C.byref(self._message), C.byref(self._length))):
            return None
        try:
            cmd = json.loads(C.string_at(self._message, self._length.value))
            _validate(cmd)
        except (ValueError, RecursionError):
            # Direct native clients can bypass send(). The session reports
            # rejected commands to chat and continues at the same boundary.
            return {"op": "invalid"}
        return cmd

    def commands(self):
        """One bounded snapshot. New arrivals wait for the next tick."""
        result = []
        for _ in range(self.lib.nx_capacity(self._channel) if not self.closed else 0):
            cmd = self.command()
            if cmd is None:
                break
            result.append(cmd)
        return result

    def seal(self):
        """Reject future sends before collecting every accepted final message."""
        if self.closed:
            return []
        _check(self.lib, self.lib.nx_seal(self._channel))
        return self.commands()

    def capacity(self, name):
        """Return the number of typed slots and independently retained raw bytes."""
        h = self._handles[name]
        return self.lib.nx_capacity(h), self.lib.nx_arena(h)

    def flush(self, timeout=30.0):
        """Wait for records to become readable, for use outside the tick path."""
        if self.closed:
            raise RuntimeError("Transport is closed")
        goals = {self._handles[name]: self.lib.nx_head(self._handles[name]) for name in STREAMS}
        for h in goals:
            _check(self.lib, self.lib.nx_request(h))
        until = time.monotonic() + timeout
        while any(self.lib.nx_flushed(h) < goal for h, goal in goals.items()):
            if self.writer.poll() is not None:
                raise RuntimeError("Journal writer exited before flush")
            if time.monotonic() >= until:
                raise TimeoutError("Journal flush timed out")
            time.sleep(.002)
        if any(self.lib.nx_dropped(h) for h in goals):
            raise RuntimeError(f"Journal overrun. See {self.gaps}")

    def close(self):
        """Wait for fsync and the journal receipt. Always release shared memory."""
        if self.closed:
            return
        try:
            _check(self.lib, self.lib.nx_seal(self._channel))
            _, err = self.writer.communicate(input=b"Q", timeout=120)
            if self.writer.returncode:
                raise RuntimeError(err.decode("utf-8", "replace").strip() or
                                   f"Journal writer failed (exit {self.writer.returncode})")
            if not json.loads(self.receipt.read_bytes()).get("complete"):
                raise RuntimeError(f"Incomplete journal receipt: {self.receipt}")
        finally:
            if self.writer.poll() is None:
                self.writer.kill()
                self.writer.communicate()
            self._cleanup()

