import io
import unittest
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from matched_capture import matched_packets, SwingingDoorRecorder, LinearErrorRecorder
from qualify_opssat import CUTOFF, training_fit
from retention.codec import Sample, RawRecord, Packet, decode_packet
from retention.recorder import RecorderConfig, Recorder
from retention.stream import read_packets
from run_matched import benchmark
from summarize_matched import retention


class MatchedTests(unittest.TestCase):
    def setUp(self):
        self.c = RecorderConfig(
            channels=1, binary64=True, budget_bytes=154, epoch_us=100
        )
        self.t = np.r_[np.arange(24), 105, 108, np.arange(300, 330)]
        self.x = np.sin(self.t.astype(float))[:, None]
        self.s = (self.t % 9 == 2).astype(float) * 10

    def packets(self, n=None, seed=1):
        return list(
            matched_packets(self.t[:n], self.x[:n], self.s[:n], self.c, [1.0], seed)
        )

    def test_scalar_lossless_and_malformed(self):
        sample = Sample(1, (0.123456789,), True)
        self.assertNotEqual(sample.values[0], float(np.float32(sample.values[0])))
        packet = Packet(0, 100, 54, (RawRecord(sample),), 1, True)
        data = packet.encode()
        self.assertEqual(len(data), 54)
        self.assertEqual(decode_packet(data), packet)
        self.assertEqual(list(read_packets(io.BytesIO(data))), [packet])
        with self.assertRaises(ValueError):
            replace(packet, binary64=False).encode()
        with self.assertRaises(ValueError):
            decode_packet(data[:32] + b"\x02\x00" + data[34:])
        with self.assertRaises(ValueError):
            Recorder("summaries", self.c)
        with self.assertRaises(ValueError):
            Recorder("uniform", self.c).observe(Sample(1, (1.0,)))

    def test_equal_bytes_gaps_and_short_hours(self):
        self.assertEqual(self.c.raw_capacity, 6)
        packets = self.packets()
        self.assertEqual(len(packets), 3)
        for row, expected in zip(packets, [154, 74, 154]):
            self.assertEqual(len(row), 8)
            self.assertEqual({len(p.encode()) for p in row.values()}, {expected})
        masks, stats = benchmark(self.t, self.x, self.s, self.c, [1.0], 1)
        self.assertEqual(stats["bytes_per_policy"], 382)
        self.assertEqual({int(mask.sum()) for mask in masks.values()}, {14})

    def test_causality_and_seed(self):
        full = self.packets()
        self.assertEqual(full, self.packets())
        self.assertEqual(full[:1], self.packets(24))
        self.assertNotEqual(full[0]["reservoir"], self.packets(seed=2)[0]["reservoir"])
        self.assertEqual(
            full[0]["reservoir"].records, self.packets()[0]["reservoir"].records
        )

    def test_controls_retain_turn(self):
        for cls in (SwingingDoorRecorder, LinearErrorRecorder):
            r = cls(self.c, [1.0])
            for i, x in enumerate([0, 1, 2, 1, 0]):
                r.observe(Sample(i, (x,), True))
            self.assertIn(
                2, [record.sample.timestamp_us for record in r.finish().records]
            )

    def test_undefined_retention_and_impossible_hits(self):
        none = {"first_hit_delay_us": {}}
        one = {"first_hit_delay_us": {"a": 42}}
        self.assertIsNone(retention(none, none)["retention_fraction"])
        self.assertEqual(retention(one, none)["retention_fraction"], 0)
        with self.assertRaises(ValueError):
            retention(none, one)

    def test_reject_evaluation_in_training(self):
        with self.assertRaisesRegex(ValueError, "pre-June"):
            training_fit(pd.DataFrame({"us": [CUTOFF]}), Path("unused"))

    def test_reject_source_precision_loss(self):
        with self.assertRaisesRegex(ValueError, "differs"):
            benchmark(self.t, self.x, self.s, replace(self.c, binary64=False), [1.0], 1)
