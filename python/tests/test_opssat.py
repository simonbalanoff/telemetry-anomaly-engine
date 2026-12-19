"""No external mission values or labels are used by these tests."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from dataset import sha256
from qualify_opssat import CUTOFF
import run_opssat as study


def fixture():
    t = np.arange(-100, 90)
    return pd.DataFrame(
        dict(
            channel="synthetic",
            us=CUTOFF + t * 1_000_000,
            segment=np.select([t < 0, t < 12, t < 20], [1, 2, 3], default=4),
            anomaly=((t >= 12) & (t < 20)).astype(int),
            value=np.sin(t) + 100 * (t == 12),
        )
    )


class StudyTests(unittest.TestCase):
    def test_transitive_closed_overlap(self):
        df = pd.DataFrame(
            dict(
                segment=[1, 1, 2, 2, 3, 3, 4, 5],
                anomaly=[1] * 7 + [0],
                us=[0, 5, 4, 8, 8, 11, 12, 10],
            )
        )
        self.assertEqual(
            study.clusters(df),
            [
                dict(start_us=0, end_us=11, segments=["1", "2", "3"]),
                dict(start_us=12, end_us=12, segments=["4"]),
            ],
        )

    def test_complete_synthetic_run(self):
        df = fixture()
        with TemporaryDirectory() as tmp, patch.object(
            study, "read_segments", return_value=df
        ):
            path = Path(tmp) / "run"
            study.evaluate(None, path, dict(synthetic=True), study.parameters(df))
            with self.assertRaises(FileExistsError):
                study.evaluate(None, path, {})
            report = json.loads((path / "report.json").read_text())
            self.assertEqual(len(report["arms"]), 320)
            self.assertEqual(report["recoverable_ids"], ["3"])
            self.assertEqual(
                len(report["primary"]["segments"]["paired_minus_swinging_door"]), 10
            )
            channel = json.loads((path / "synthetic" / "channel.json").read_text())
            self.assertEqual(channel["full"]["first_hit_delay_us"], {"3": 0})
            self.assertEqual(channel["full"]["normal_scorable"], 81)
            for cap in study.BUDGETS:
                for seed in study.SEEDS:
                    costs = {
                        report["arms"][f"{cap}-{seed}-{policy}"]["encoded_bytes"]
                        for policy in study.POLICIES
                    }
                    self.assertEqual(costs, {34 + 20 * min((cap - 34) // 20, 90)})

    def test_training_and_labels_cannot_change_packets(self):
        df = fixture()
        with TemporaryDirectory() as tmp:

            def run(name):
                return study.score_channel(df, Path(tmp) / name, (1024,), (0,))

            original = run("first")
            df.loc[df.us >= CUTOFF, "anomaly"] = 0
            nominal = run("nominal")
            self.assertEqual(
                original["runs"]["1024-0"]["costs"], nominal["runs"]["1024-0"]["costs"]
            )
            report = study.summarize({"synthetic": nominal}, [], (1024,), (0,))
            self.assertIsNone(report["primary"]["segments"]["mean_difference"])
            df.loc[df.us >= CUTOFF, "value"] *= 50
            changed = run("changed")
            self.assertEqual(original["forecast"], changed["forecast"])
            self.assertEqual(original["trigger"], changed["trigger"])

    def test_cluster_pairing_and_missing_input(self):
        with self.assertRaises(ValueError):
            study.evidence({"1"}, {"2"})
        df = fixture()
        with TemporaryDirectory() as tmp:

            def missing(times, *args):
                mask = np.ones(len(times), dtype=bool)
                mask[11:21] = False
                mask[12] = True
                return {p: mask for p in study.POLICIES}, {"bytes_per_policy": 10}

            with patch.object(study, "benchmark", side_effect=missing):
                row = study.score_channel(df, Path(tmp) / "miss", (1024,), (0,))
            self.assertEqual(
                row["runs"]["1024-0"]["results"]["paired"]["retention"]["missed"], ["3"]
            )

    def test_reject_changed_calibration_before_capture(self):
        df = fixture()
        fit = study.parameters(df)["synthetic"]
        fit["trigger"] += 1
        with TemporaryDirectory() as tmp, patch.object(study, "benchmark") as capture:
            with self.assertRaisesRegex(ValueError, "Calibration changed"):
                study.score_channel(df, Path(tmp) / "run", expected=fit)
            capture.assert_not_called()

    def test_lock_validation(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            path = root / "code"
            path.write_text("first")
            lock = dict(environment=study.environment(), files={"code": sha256(path)})
            study.verify_files(root, lock)
            path.write_text("second")
            with self.assertRaisesRegex(ValueError, "Frozen file"):
                study.verify_files(root, lock)
            lock["environment"]["python"] = "changed"
            with self.assertRaisesRegex(ValueError, "versions"):
                study.verify_files(root, lock)
