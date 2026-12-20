import unittest
import numpy as np
import pandas as pd
from followup.independent import OUT, groups, selection, workload, complete
from followup.sensitivity import estimates


class AuditTests(unittest.TestCase):
    def test_boundary_and_first_only(self):
        idx = np.array([0, 25, 51])
        labels = np.array([-1] * 25 + [1] * 26 + [2])
        self.assertEqual(len(groups(idx, 25)), 2)
        report = workload(idx, labels)
        self.assertEqual(report[0]["first_only"], 1)
        self.assertEqual(report[0]["touched"], 2)
        self.assertEqual(report[1]["multi_event"], 1)
        self.assertEqual(workload(np.array([], int), labels)[0]["episodes"], 0)

    def test_reservoir_and_capacity(self):
        for n in (1, 5, 19, 49, 300):
            pool = complete(n, 300, 2)
            self.assertEqual(len(set(pool)), min(n, 49))
            for arm in selection(np.arange(n), 1.0, 0.1):
                self.assertLessEqual(len(arm), min(n, 49))
                self.assertTrue(arm <= set(range(n)))

    def test_primary(self):
        scores = pd.read_csv(OUT / "scores.csv.gz")
        primary = scores.query("0<=seed<=2")
        paired = primary.groupby(["channel", "policy"]).score.mean().unstack().dropna()
        row = estimates(paired)
        self.assertEqual(
            (row["n"], row["wins"], row["losses"], row["ties"]), (55, 8, 1, 46)
        )
        self.assertEqual(row["p"], 20 / 512)
        self.assertAlmostEqual(row["diff"], 0.043939394)
        self.assertLess(row["low"], 0)
        self.assertGreater(row["high"], 0)
        self.assertEqual(len(scores), 64 * 31 * 2)

    def test_influence_and_grouping(self):
        influence = pd.read_csv(OUT / "leave_one_out.csv")
        self.assertEqual(influence[influence.low > 0].omitted.tolist(), ["E-8"])
        self.assertTrue((influence["diff"] > 0).all())
        frame = pd.read_csv(OUT / "grouping.csv").query("policy=='hybrid'")
        for gap, episodes, hits in [(25, 641, 48), (30, 571, 48), (35, 514, 47)]:
            row = frame[(frame.gap == gap) & (frame.detector == "ar1")].iloc[0]
            self.assertEqual((row.episodes, row.first_only), (episodes, hits))
        selected = frame[frame.gap == 30]
        self.assertTrue((selected.touched == selected.first_only).all())
