"""Build with make -C native/transport then run python3 -B tests/test_ring.py.

These tests use private transient files. No runtime checkout, graphics card,
recording, network or previously running service is needed.
"""
from __future__ import annotations

import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from mirum_analysis.nexus_ring import DTYPES, METRICS, Transport, send


# A C++ client verifies the independent read path, wrap and a return message.
PROBE = r"""
#include "transport/ring.hpp"
#include <cassert>
#include <cmath>
#include <cstdio>
int main(int argc, char** argv) {
    assert(argc == 2);
    using namespace nexus;
    Ring bus(argv[1], "bus");
    Ring pulses(argv[1], "pulses");
    Ring telemetry(argv[1], "telemetry");
    Ring control(argv[1], "commands");
    Record r;
    assert(!telemetry.read(1, r) && !telemetry.summary(1, r)); // busy slot
    assert(!telemetry.read(2, r) && !telemetry.summary(2, r)); // mismatched trailer
    assert(telemetry.read(3, r) && r.tick == 3);
    assert(bus.read(1, r));
    assert(r.tick == 9007199254740993LL && r.get("seq_8") == 49.0);
    assert(r.get("sie_0") == 41.0 && r.get("adc_3") == 44.0);
    assert(r.get("surprise") == 0.5 && std::isnan(r.get("signal")));
    assert(bus.unit("live") == "walkers");
    assert(!pulses.read(1, r)); // rolled out of raw arena
    assert(pulses.raw_oldest() == 2 && pulses.oldest() == 1);
    assert(pulses.summary(1, r) && r.get("spikes") == 1);
    assert(pulses.read(3, r) && r.tick == 3 && r.get("spikes") == 3);
    assert(r.json.find("last row") != std::string::npos);
    assert(r.json.size() > 800000 && r.json.back() == '}');
    assert(control.send("malformed"));
    assert(control.send("{\"op\":\"text\",\"text\":\"from cpp\"}"));
}
"""


class RingTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.rings = self.root / "ipc"
        self.output = self.root / "session"
        self.prefix, self.timestamp = "boundary_test_" + "a" * 64, "20261215T214500Z"

    def open(self):
        return Transport(self.rings, self.output, self.prefix, self.timestamp, size_mb=8)

    def test_raw_summary_compatibility_and_wrap(self):
        subprocess.run([sys.executable, "-B", ROOT / "native/transport/generate.py", "--check"], check=True)
        probe = self.root / "probe"
        subprocess.run([os.environ.get("CXX", "g++"), "-std=c++17", "-O2", "-I", ROOT / "native",
                        "-x", "c++", "-", "-o", probe], text=True, input=PROBE, check=True)
        with self.open() as tx:
            self.assertLessEqual(sum(p.stat().st_size for p in self.rings.iterdir()), 8 * 1024**2)
            self.assertEqual(self.rings.stat().st_mode & 0o777, 0o700)
            vector = list(range(41, 50))
            tx.publish("bus", dict(seq=vector, adc=vector, sie=vector,
                                  tick=2**53 + 1, surprise=0.5))
            for name in METRICS:
                f = self.rings / (name + ".ring")
                with f.open("rb") as file:
                    header = np.fromfile(file, dtype="<u8", count=24)
                    self.assertEqual(header[4], DTYPES[name].itemsize)
                    if name == "bus":
                        row = np.fromfile(file, dtype=DTYPES[name], count=1)[0]
                        self.assertEqual(row["begin"], row["finish"])
                        self.assertEqual(row["tick"], 2**53 + 1)
                        self.assertEqual(row["adc_3"], 44)
                        self.assertTrue(math.isnan(row["signal"]))
            original = []
            for i in (1, 2, 3):
                raw = json.dumps({"tick": i, "text": "αβ\n" + "x" * 850000 + ("last row" if i == 3 else "")},
                                 ensure_ascii=False).encode() + b"\n"
                tx.publish("pulses", raw, tick=i, spikes=i)
                tx.flush()
                original.append(raw)
            self.assertEqual(tx.paths["pulses"].read_bytes(), b"".join(original))
            self.assertEqual(tx.paths["pulses"].name, f"{self.prefix}_pulses_{self.timestamp}.jsonl")
            # Inject two incomplete copies in this disposable mapping, after
            # the journal writer has already consumed the intact originals.
            for i in (1, 2, 3):
                tx.publish("telemetry", {"tick": i})
            tx.flush()
            slots = np.memmap(self.rings / "telemetry.ring", mode="r+", offset=192,
                              dtype=DTYPES["telemetry"], shape=(3,))
            slots[0]["begin"] = 3
            slots[1]["finish"] = 2
            slots.flush()
            del slots
            subprocess.run([probe, self.rings], check=True)
            self.assertEqual(tx.command(), dict(op="invalid"))
            self.assertEqual(tx.command(), dict(op="text", text="from cpp"))
        self.assertFalse(self.rings.exists())
        self.assertFalse(tx.gaps.exists())
        self.assertTrue(json.loads(tx.receipt.read_text())["complete"])

    def test_messages_preserve_order_do_not_overwrite_and_seal(self):
        with self.open() as tx:
            for malformed in ("", "é" * 32769, None):
                with self.assertRaises(ValueError):
                    send(self.rings, {"op": "text", "text": malformed})
            self.assertIsNone(tx.command())
            messages = [dict(op="text", text=f"αβ\n{i}") for i in range(tx.capacity("commands")[0])]
            for message in messages:
                self.assertTrue(send(self.rings, message))
            self.assertFalse(send(self.rings, {"op": "stop"}))
            self.assertEqual(tx.commands(), messages)
            long = dict(op="text", text="\0" * 65536)
            self.assertTrue(send(self.rings, long))
            self.assertFalse(send(self.rings, long))
            self.assertEqual(tx.seal(), [long])
            self.assertFalse(send(self.rings, {"op": "resume"}))
            self.assertEqual(tx.seal(), [])
        with self.assertRaises(FileNotFoundError):
            send(self.rings, {"op": "stop"})

    def test_batch_encode_preserves_exact_native_bytes_and_nested_data(self):
        original = []
        expected_bus = []
        with self.open() as tx:
            for tick in range(6):
                sorted_keys = bool(tick % 2)
                obs = [dict(kind="memory", surface=5, node=7, seq=tick, w=1.0 / 7, text="αβ\n")]
                pulse = dict(schema="mirum.pulses.v1", tick=tick, spikes=[], observations=obs)
                if tick in (2, 3):
                    pulse["nested"] = {"observations": None}
                if tick in (4, 5):
                    obs.clear()
                bus = dict(tick=tick, observations=obs, count=len(obs))
                line = json.dumps(pulse, ensure_ascii=False, sort_keys=sorted_keys).encode() + b"\n"
                tx.pulse_batch(pulse, bus, sort_keys=sorted_keys, spikes=0)
                self.assertIs(pulse["observations"], obs)
                original.append(line)
                expected_bus.append(bus)
        self.assertEqual(tx.paths["pulses"].read_bytes(), b"".join(original))
        self.assertEqual([json.loads(x) for x in tx.paths["bus"].read_bytes().splitlines()], expected_bus)

    def test_overrun_is_counted_and_never_silently_accepted(self):
        with self.assertRaisesRegex(RuntimeError, "lost records"):
            with self.open() as tx:
                n = tx.capacity("telemetry")[0]
                tx.writer.send_signal(signal.SIGSTOP)
                try:
                    os.waitpid(tx.writer.pid, os.WUNTRACED)
                    for i in range(n + 77):
                        tx.publish("telemetry", {"tick": i})
                finally:
                    tx.writer.send_signal(signal.SIGCONT)
        receipt = json.loads(tx.receipt.read_text())
        self.assertFalse(receipt["complete"])
        self.assertEqual(receipt["lost"], 77)
        self.assertEqual(json.loads(tx.gaps.read_text()), {"stream": "telemetry", "first": 1, "last": 77})
        rows = tx.paths["telemetry"].read_text().splitlines()
        self.assertEqual([json.loads(row)["tick"] for row in rows], list(range(77, n + 77)))
        self.assertFalse(self.rings.exists())

    def test_oversized_record_and_writer_failure_surface(self):
        with self.assertRaisesRegex(RuntimeError, "1 lost"):
            with self.open() as tx:
                with self.assertRaises(BufferError):
                    tx.publish("maps", {"tick": 0, "text": "x" * tx.capacity("maps")[1]})
        self.assertFalse(self.rings.exists())
        self.output = self.root / "failure"
        with self.assertRaisesRegex(RuntimeError, "Journal writer failed"):
            with self.open() as tx:
                tx.writer.kill()
                tx.writer.wait(timeout=5)
        self.assertFalse(self.rings.exists())

    def test_existing_journal_is_preserved(self):
        self.output.mkdir()
        prior = self.output / f"{self.prefix}_telemetry_{self.timestamp}.jsonl"
        prior.write_bytes(b"prior\n")
        with self.assertRaises(RuntimeError):
            self.open()
        self.assertEqual(prior.read_bytes(), b"prior\n")
        self.assertFalse(self.rings.exists())


if __name__ == "__main__":
    unittest.main()

