"""Audit the published OPS-SAT results without loading mission telemetry."""

import unittest

from report_opssat import RESULTS, analyze, inspect_run


class ReportTests(unittest.TestCase):
    def test_archived_comparison(self):
        report, channels = inspect_run(RESULTS / "opssat-v1")
        rows, primary, per_channel = analyze(report, channels)
        self.assertEqual((len(rows), len(primary), len(per_channel)), (320, 10, 70))
        self.assertTrue(all(row["paired_only"] == 95 for row in primary))
        self.assertTrue(all(row["door_only"] == 0 for row in primary))

    def test_inconsistent_cost_is_rejected(self):
        report, channels = inspect_run(RESULTS / "opssat-v1")
        report["arms"]["256-0-paired"]["encoded_bytes"] += 1
        with self.assertRaisesRegex(ValueError, "Total bytes"):
            analyze(report, channels)

    def test_altered_contrast_is_rejected(self):
        report, channels = inspect_run(RESULTS / "opssat-v1")
        report["primary"]["segments"]["mean_difference"] = 0
        with self.assertRaisesRegex(ValueError, "Primary estimate"):
            analyze(report, channels)
