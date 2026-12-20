import unittest
import random
from retention.codec import Sample
from retention.recorder import RecorderConfig
from transfer_policies import Delta, Squish, WindowPolicy, ReplacementRecorder
from report_transfer import contrast


class TransferTests(unittest.TestCase):
    def setUp(self):
        self.cfg = RecorderConfig(
            channels=1, binary64=True, threshold=2, budget_bytes=256
        )

    def selected(self, arm, values):
        for i, v in enumerate(values):
            arm.observe(
                Sample(i, (float(v),), True), abs(v - values[i - 1]) if i else 0
            )
        return [r.sample.timestamp_us for r in arm.finish().records]

    def test_delta_uses_last_report(self):
        self.assertEqual(
            self.selected(Delta(self.cfg, [1]), [0, 1, 2, 3, 4, 5, 4, 3, 2]),
            [0, 2, 4, 8],
        )

    def test_squish_preserves_endpoints_and_propagates(self):
        arm = Squish(self.cfg, [1])
        for i in range(12):
            arm.observe(Sample(i, (float(i * i),), True))
        self.assertEqual([v.timestamp_us for v in arm.vertices], list(range(10)) + [11])
        self.assertEqual(arm.cost[-2:], [2, 1])

    def test_variant_matches_frozen_selection(self):
        rng = random.Random(3)
        for n in (2, 7, 17, 100, 1000):
            values = [rng.randrange(6) for _ in range(n)]
            self.assertEqual(
                self.selected(ReplacementRecorder(self.cfg, [1]), values),
                self.selected(WindowPolicy(self.cfg, [1]), values),
            )

    def test_snapshots_do_not_fill_with_points(self):
        self.assertEqual(
            self.selected(
                WindowPolicy(self.cfg, [1], fraction=100, tail="none"), [0] * 30
            ),
            [0],
        )

    def test_overlapping_windows(self):
        x = [0] * 4 + [3] + [0] * 20

        def selection(share):
            return self.selected(
                WindowPolicy(self.cfg, [1], fraction=100, tail="none", share=share), x
            )

        self.assertEqual(len(selection(True)), 9)
        self.assertEqual(len(selection(False)), 8)

    def test_exact_sign(self):
        self.assertEqual(contrast([0] * 5)["sign_p"], 1)
        self.assertEqual(contrast([0] + [1] * 6)["sign_p"], 0.03125)


class ArchiveTests(unittest.TestCase):
    def test_published_contrast_and_costs(self):
        import gzip
        import json
        from pathlib import Path
        from report_transfer import paired, summarize

        folder = Path(__file__).resolve().parents[2] / "docs/results/transfer"
        with gzip.open(folder / "validation.json.gz") as stream:
            records = json.load(stream)
        self.assertEqual(len(records), 64)
        self.assertEqual(sum(r["events"] for r in records), 83)
        for r in records:
            self.assertEqual(len(r["runs"]), 72)
            for run in r["runs"]:
                blocks, remainder = divmod(r["n"], 300)
                k = (run["cap"] - 34) // 20
                slots = blocks * k + min(remainder, k)
                self.assertEqual(run["filled"], slots)
                self.assertLessEqual(run["raw"], slots)
                self.assertEqual(
                    run["bytes"], 20 * slots + 34 * (blocks + bool(remainder))
                )
        summary = summarize(records)
        self.assertEqual(len(summary), 192)
        table = paired(records)
        row = table.query(
            "mission=='pooled' and comparator=='snapshots' and cap==1024"
        ).iloc[0]
        self.assertEqual((row.wins, row.losses, row.ties), (8, 1, 46))
        self.assertAlmostEqual(row.difference, 0.0439393939)
        self.assertLess(row.low, 0)
        self.assertGreater(row.high, 0)
        self.assertEqual(row.sign_p, 0.0390625)
