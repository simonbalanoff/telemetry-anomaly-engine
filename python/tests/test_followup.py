"""Check published claims, including agreement with the unchanged transfer archive."""

import gzip
import json
import random
import unittest
import numpy as np
import pandas as pd
from followup.study import OUT, fragments, goes, tie_row
from followup.fast import FastRecorder
from replacement_recorder import ReplacementRecorder, GAP
from retention.codec import Sample
from retention.recorder import RecorderConfig
from transfer_data import STUDY


class FollowupTests(unittest.TestCase):
    def test_episode_parent_accounting(self):
        for selected, expected in [
            ([], (2, 0, 2, 0)),
            ([0, 10], (2, 2, 1, 1)),
            ([0, 5, 10, 20], (2, 2, 0, 0)),
        ]:
            res = fragments(np.array([0, 5, 10, 20]), np.array(selected), 5)
            self.assertEqual(tuple(res.values()), expected)
        with self.assertRaises(ValueError):
            fragments(np.array([0, 10]), np.array([1]), 5)

    def test_byte_equivalence(self):
        rng = random.Random(18)
        for cap in (256, 512, 1024, 4096):
            cfg = RecorderConfig(channels=1, binary64=True, budget_bytes=cap)
            for options in (
                {},
                {"context": False},
                {"coverage": False},
                {"rank_context": False},
            ):
                a, b = [
                    cls(cfg, [1], **options)
                    for cls in (FastRecorder, ReplacementRecorder)
                ]
                t = 0
                for i in range(1200):
                    t += rng.choice([1] * 30 + [GAP + 1])
                    x = Sample(t, (float(rng.randrange(4)),), True)
                    score = rng.randrange(4, 11)
                    x1, x2 = a.observe(x, score), b.observe(x, score)
                    self.assertEqual(x1, x2)
                    if x1:
                        self.assertEqual(x1.encode(), x2.encode())
                self.assertEqual(a.finish().encode(), b.finish().encode())
                self.assertIsNone(a.finish())

    def test_ties(self):
        with gzip.open(STUDY / "validation.json.gz") as f:
            recs = json.load(f)
        ties = pd.DataFrame(map(tie_row, recs))
        self.assertEqual(
            ties.group.value_counts().to_dict(),
            dict(ceiling=37, floor=7, partial=2, unscorable=9, win=8, loss=1),
        )
        stress = pd.read_csv(OUT / "stress.csv.gz")
        frozen = stress.query("scenario=='base'").merge(ties)
        tied = frozen[frozen.group.isin(["ceiling", "floor", "partial"])]
        self.assertTrue(tied.same_hits.all())
        self.assertEqual(
            tied[tied.kept_endpoints != tied.shared_endpoints].channel.nunique(), 28
        )
        floor = tied.query("group=='floor' and seed==0 and policy=='hybrid' and full>0")
        self.assertEqual(
            floor.detector.value_counts().to_dict(), {"shift": 2, "persistent": 5}
        )
        self.assertEqual(floor.full_endpoints.sum(), 17)
        self.assertEqual(len(stress), 64 * 5 * 4 * 2 * 3)
        self.assertTrue((stress.hits <= stress.full).all())
        self.assertTrue((stress.stable_hits <= stress.common).all())
        self.assertTrue(
            (stress.groupby(["channel", "scenario"]).cost.nunique() == 1).all()
        )

    def test_alarm_claims(self):
        raw = pd.read_csv(OUT / "alarms.csv.gz")
        self.assertTrue((raw.full - raw.lost + raw.extra == raw.retained).all())
        forecast = raw.query("policy=='hybrid' and detector=='ar1' and gap==300")
        for _, g in forecast.groupby("seed"):
            self.assertEqual(
                g[["positive", "kept", "full", "retained", "lost", "extra"]]
                .sum()
                .tolist(),
                [21350, 2618, 156, 403, 9, 256],
            )

    def test_goes_replay(self):
        fresh, alarms = goes()
        for rows, name in [(fresh, "goes"), (alarms, "goes-alarms")]:
            pd.testing.assert_frame_equal(
                pd.DataFrame(rows),
                pd.read_csv(OUT / (name + ".csv.gz")),
                check_dtype=False,
            )

    def test_tables(self):
        for name in ("stress", "alarms", "goes", "goes-alarms"):
            df = pd.read_csv(OUT / (name + ".csv.gz"))
            keys = [
                k for k in ("scenario", "cap", "policy", "gap", "detector") if k in df
            ]
            expected = (
                df.groupby(keys + ["seed"])
                .sum(numeric_only=True)
                .groupby(keys)
                .mean()
                .reset_index()
            )
            pd.testing.assert_frame_equal(
                expected,
                pd.read_csv(OUT / (name + ".csv")),
                check_dtype=False,
                rtol=1e-6,
            )
