"""Small controls for two distinct generations of boundary logs."""
import gzip
import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from mirum_analysis.events import analyze


def tick(t):
    return dict(trace_kind="tick_completed", tick=t)


def say(t, text):
    return dict(type="macro", macro="say", args=dict(why=dict(t=t, phase=4), text=text))


def status(t):
    return dict(type="text", payload=dict(type="status", t=t))


def message(text):
    return dict(type="text", payload=dict(type="text", msg=text))


def encode(rows):
    return "".join(json.dumps(o) + "\n" for o in rows).encode()


class TestEvents(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.run_dir = Path(temp.name)

    def stream(self, rows, filename="motor_traces.jsonl"):
        p = self.run_dir / filename
        p.parent.mkdir(exist_ok=True, parents=True)
        data = encode(rows)
        p.write_bytes(gzip.compress(data) if p.suffix == ".gz" else data)
        return p

    def test_motor_receipts_are_linked_once_without_text(self):
        event = dict(motor_trace_id="motor-secret", tick=1)
        rx = dict(receptor_event_id="receptor-secret", source="reafference")
        k = dict(trace_kind="keyboard_output_event",
                 payload=dict(motor_trace_id="motor-secret", output_text="private", press_count=1))
        rows = [dict(event, trace_kind=s) for s in ("release_event", "witness_event", "utd_actuation")]
        rows += [k, dict(event, trace_kind="reafference_pair", output_event=k),
                 dict(rx, tick=1, trace_kind="afferent_reaction", delivery_stage="accepted"), tick(1),
                 dict(rx, tick=2, trace_kind="receptor_polled"),
                 dict(rx, tick=2, trace_kind="receptor_conditioned"),
                 dict(rx, tick=2, trace_kind="receptor_applied", delivery_stage="applied"),
                 dict(event, tick=2, trace_kind="reafference_complete",
                      complete=True, in_order=True, duplicate_indices=False), tick(2)]
        path = self.stream(rows, "motor_traces.jsonl.gz")
        report = analyze(path)
        m = report["metrics"]
        for key in ("linked_releases", "keyboard_outputs", "nonempty_outputs", "linked_applications",
                    "ordered_completions", "mean_accept_to_poll_ticks", "mean_actuation_to_completion_ticks"):
            self.assertEqual(m[key], 1, key)
        self.assertNotIn("say_events", m)
        for raw in ("motor-secret", "receptor-secret", "private"):
            self.assertNotIn(raw, json.dumps(report, allow_nan=False))

    def test_suppression_rejection_and_direct_recording(self):
        rows = [dict(trace_kind="afferent_reaction", source="reafference"),
                dict(trace_kind="receptor_rejected", receptor_event_id="rx1"),
                dict(trace_kind="ute_input", receptor_event_id="rx2", tick=4, delivery_stage="accepted"),
                dict(trace_kind="receptor_polled", receptor_event_id="rx2", tick=5),
                dict(trace_kind="receptor_applied", receptor_event_id="rx2", tick=5, delivery_stage="suppressed")]
        r = analyze(self.stream(rows))
        m = r["metrics"]
        self.assertEqual([m[k] for k in ("accepted","rejected","suppressed","applied")], [1,1,1,0])
        self.assertEqual(sum(x["observation_only"] for x in r["tables"]["by_source"]), 1)

    def test_gap_and_rolling_segment(self):
        self.stream([tick(0)], "archived/20261201_223344/motor_traces.jsonl")
        self.stream([tick(2)])
        report = analyze(self.run_dir)
        self.assertEqual(report["metrics"]["completed_ticks"], 2)
        self.assertEqual(len(report["inputs"]), 2)
        self.assertTrue(any("discontinuous" in s for s in report["warnings"]))

    def test_bad_input(self):
        for rows in ([], [None], [{"msg":"tick"}], [tick(-2)], [tick(True)], [tick(4),tick(4)], [dict(tick(3),endo_tick=1)],
                     [tick(3),status(4)], [dict(tick(0),run_id="a"), dict(tick(1),run_id="b")],
                     [dict(trace_kind="ute_input", receptor_event_id="rx", delivery_stage="accepted")]*2,
                     [status(3),status(1)]):
            with self.assertRaises(ValueError):
                analyze(self.stream(rows))
        for data in ('{"trace_kind":"tick_completed","tick":1,"tick":2}', '{"tick"'):
            path = self.stream([])
            path.write_text(data, encoding="utf8")
            with self.assertRaises(ValueError):
                analyze(path)

    def test_session_continuity_requires_runtime_and_clock(self):
        for i in range(2):
            p = self.stream([tick(i)], f"session-{i}/motor_traces.jsonl")
            end = p.parent / "end.json"
            end.write_text(json.dumps(dict(start=i, next_tick=i+1, runtime={"runtime_sha256":"match"})))
        self.assertEqual(analyze(self.run_dir)["metrics"]["sessions"], 2)
        for start, sig in ((2,"match"),(1,"other")):
            end.write_text(json.dumps(dict(start=start, next_tick=start+1, runtime={"runtime_sha256":sig})))
            with self.assertRaises(ValueError):
                analyze(self.run_dir)

    def test_vdm_historical_inputs_exclude_future_and_same_tick(self):
        archive = self.run_dir / "utd_events.zip"
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr("utd_events.jsonl.20260222_101634.jsonl", encode([status(1),say(1,"secret new tokens")]))
            z.writestr("utd_events.jsonl.20260222_091942.jsonl", encode([message("a b c"),status(0),
                                                                       message("secret new tokens")]))
        self.stream([say(2, "secret new tokens"),status(2),message("pending")],"utd_events.jsonl")
        r = analyze(self.run_dir)
        self.assertEqual([i["prior_trigram_fraction"] for i in r["tables"]["say_overlap"]], [0, 1])
        self.assertEqual(r["metrics"]["unplaced_inputs"], 1)
        self.assertEqual(r["metrics"]["prior_trigram_fraction"], .5)
        self.assertNotIn("secret", json.dumps(r, allow_nan=False))
        self.stream([status(0)], "utd_events_.20260222_091942.jsonl")
        with self.assertRaises(ValueError):
            analyze(self.run_dir)

    def test_legacy_exchange_csv(self):
        p = self.run_dir/"exchange.csv"
        p.write_text("t,speaker,text\n3,Justin,a b c\n5,Aura,a b c\n", encoding="utf8")
        e = analyze(p)["tables"]["say_overlap"][0]
        self.assertEqual(e["prior_input_lag"], 2)
        self.assertEqual(e["prior_tick_jaccard"], 1)
        self.assertIsNone(e["same_tick_jaccard"])

    def test_zstd_multiple_frames(self):
        try:
            import zstandard
        except ImportError:
            self.skipTest("optional zstandard")
        p = self.run_dir / "motor_traces.jsonl.zst"
        p.write_bytes(b"".join(zstandard.ZstdCompressor().compress(encode([tick(i)])) for i in (0,1)))
        self.assertEqual(analyze(self.run_dir)["metrics"]["completed_ticks"],2)
