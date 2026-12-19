import gzip
import json
import unittest
from dataclasses import replace
import numpy as np

from replacement_recorder import ReplacementRecorder, RankedControl, GAP
from retention.recorder import RecorderConfig, Reason
from retention.codec import Sample, decode_packet
from run_replacement import capture, receiver_scores
from report_replacement import combine
from report_opssat import RESULTS, inspect_run


class ReplacementTests(unittest.TestCase):
    def setUp(self):
        self.config = RecorderConfig(
            channels=1, binary64=True, budget_bytes=256, epoch_us=100
        )

    def test_late_trigger_can_displace_early_context(self):
        for rank, center in [(True, 80), (False, 10)]:
            rec = ReplacementRecorder(self.config, [1], rank_context=rank)
            for i in range(100):
                rec.observe(Sample(i, (0.0,), True), {10: 9.0, 80: 10.0}.get(i, 0))
                self.assertLessEqual(len(rec.points), 11)
                self.assertLessEqual(len(rec.windows), 11)
            packet = rec.finish()
            self.assertIsNone(rec.finish())
            self.assertEqual(decode_packet(packet.encode()), packet)
            reasons = {r.sample.timestamp_us: r.reason for r in packet.records}
            self.assertEqual(len(reasons), 11)
            self.assertTrue(reasons[center] & Reason.TRIGGER)
            for j in range(1, 4):
                self.assertTrue(reasons[center - j] & Reason.PRE_TRIGGER)
                self.assertTrue(reasons[center + j] & Reason.POST_TRIGGER)

    def test_coverage_and_bounded_state(self):
        rec = ReplacementRecorder(replace(self.config, budget_bytes=1024), [1])
        for i in range(100):
            rec.observe(Sample(i, (float(i % 3),), True), 20)
        stamps = [r.sample.timestamp_us for r in rec.finish().records]
        self.assertTrue({0, 25, 50, 75} <= set(stamps))
        self.assertEqual(len(stamps), 49)

    def test_gap_and_hour_reset(self):
        rec = ReplacementRecorder(replace(self.config, epoch_us=2 * GAP), [1])
        for i in [0, 1, 2, 3, GAP + 4, GAP + 5, GAP + 6, GAP + 7]:
            rec.observe(Sample(i, (0.0,), True), 10)
        packet = rec.observe(Sample(2 * GAP, (0.0,), True), 10)
        self.assertFalse(any(r.reason & Reason.TRIGGER for r in packet.records))
        self.assertEqual(len(rec.ring), 1)

    def test_ranked_point_admission_and_ties(self):
        for best, last in [(False, 10), (True, 11)]:
            rec = RankedControl(self.config, [1], linear=False, cutoff=3, replace=best)
            for i in range(12):
                rec.observe(Sample(i, (0.0,), True), 4 if i == 11 else 3)
            self.assertEqual(
                [r.sample.timestamp_us for r in rec.finish().records],
                list(range(10)) + [last],
            )

    def test_exact_cost_irregular_stream_and_causality(self):
        def run(n):
            t = np.arange(n)
            x = np.sin(t)[:, None]
            return capture(t, x, np.abs(x[:, 0]) * 12, self.config, [1.0], 0.1, [0, 1])

        a, _, _, cost = run(100)
        b, _, _, more = run(103)
        self.assertEqual(cost, 254)
        self.assertEqual(more, 254 + 94)
        for seed in a:
            for name, mask in a[seed].items():
                np.testing.assert_array_equal(mask, b[seed][name][:100])

    def test_window_unavailable_across_gap(self):
        class Model:
            mean = np.array([0.0])
            sigma = np.array([1.0])

            def scores(self, t, x):
                return np.r_[np.nan, np.where(np.diff(t) > GAP, np.nan, 1.0)]

        t = np.arange(10)
        t[5:] += GAP
        scores = receiver_scores(t, np.arange(10.0)[:, None], Model())
        for k in ("shift", "persistent"):
            np.testing.assert_array_equal(
                np.flatnonzero(np.isfinite(scores[k][0])), [4, 9]
            )
        self.assertEqual(scores["shift"][0][-1], 2.5)

    def test_archived_controls_match_frozen_results(self):
        report, archive = inspect_run(RESULTS / "opssat-v1")
        data = {
            c: json.loads(
                gzip.decompress(
                    (RESULTS / "replacement" / c / "results.json.gz").read_bytes()
                )
            )
            for c in archive
        }
        rows, timing = combine(data, archive, report["clusters"])
        self.assertEqual(len(rows), 2560)
        self.assertEqual(len(timing), 640)
        self.assertEqual(
            {
                r["retained"]
                for r in rows
                if r["cap"] == 1024
                and r["detector"] == "ar1"
                and r["policy"] == "hybrid"
            },
            {208},
        )
