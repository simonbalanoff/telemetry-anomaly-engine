"""Check the method note against a batch specification on synthetic epochs."""

import random
import unittest

from matched_capture import fill_packets
from replacement_recorder import GAP, ReplacementRecorder
from retention.codec import Sample
from retention.randomized import RandomizedRecorder
from retention.recorder import Reason, RecorderConfig


def batch(times, values, scores, config):
    k = config.raw_capacity
    strata = max(1, k // 10)
    cap = min(k - strata, max(7, 3 * k // 5))
    first = {}
    points, windows = [], []
    for i, t in enumerate(times):
        first.setdefault(t * strata // config.epoch_us, i)
        if not 0 < i < len(times) - 1:
            continue
        if max(t - times[i - 1], times[i + 1] - t) > GAP:
            continue
        weight = (t - times[i - 1]) / (times[i + 1] - times[i - 1])
        predicted = values[i - 1] + weight * (values[i + 1] - values[i - 1])
        error = abs(values[i] - predicted)
        points.append((-error, i))
        if 3 <= i < len(times) - 3 and scores[i] >= config.threshold:
            if all(times[j + 1] - times[j] <= GAP for j in range(i - 3, i + 3)):
                windows.append((-(scores[i] + error), i))

    protected = set()
    for _, i in sorted(windows)[:k]:
        candidate = protected.union(range(i - 3, i + 4))
        if len(candidate) <= cap:
            protected = candidate
    selected = set(first.values()) | protected
    for _, i in sorted(points)[:k]:
        if len(selected) < k:
            selected.add(i)
    return selected, protected


class RecorderFormalTests(unittest.TestCase):
    def test_batch_equivalence_and_context_bounds(self):
        for budget in (154, 174, 194, 256, 314, 1024):
            for seed in range(20):
                with self.subTest(budget=budget, seed=seed):
                    self.check_epoch(budget, seed)

    def check_epoch(self, budget, seed):
        rng = random.Random(seed)
        n = (1, 6, 7, 35, 150)[min(seed, 4)]
        times = [0]
        while len(times) < n:
            step = rng.choice([1] * 15 + [3, GAP, GAP + 1]) if seed % 2 else 1
            times.append(times[-1] + step)
        values = [rng.randrange(4) if seed % 3 else 0 for _ in times]
        scores = [rng.choice([5, 6, 7]) if seed % 3 else 6 for _ in times]
        config = RecorderConfig(
            channels=1, binary64=True, budget_bytes=budget, epoch_us=times[-1] + 1
        )
        arms = dict(
            hybrid=ReplacementRecorder(config, [1]),
            plain=ReplacementRecorder(config, [1], context=False),
            reservoir=RandomizedRecorder("reservoir", config, seed),
        )
        for t, x, g in zip(times, values, scores):
            for arm in arms.values():
                arm.observe(Sample(t, (float(x),), True), g)
        packets = {name: arm.finish() for name, arm in arms.items()}
        index = {t: i for i, t in enumerate(times)}

        def indices(packet, flags=None):
            return {
                index[r.sample.timestamp_us]
                for r in packet.records
                if flags is None or flags & r.reason
            }

        selected, protected = batch(times, values, scores, config)
        flags = Reason.TRIGGER | Reason.PRE_TRIGGER | Reason.POST_TRIGGER
        self.assertEqual(indices(packets["hybrid"]), selected)
        self.assertEqual(indices(packets["hybrid"], flags), protected)
        filled = dict(fill_packets(packets, seed))
        for packet in filled.values():
            self.assertEqual(
                len(packet.encode()), 34 + 20 * min(n, config.raw_capacity)
            )
            self.assertLessEqual(len(packet.encode()), budget)
        before, after = indices(filled["plain"]), indices(filled["hybrid"])
        self.assertEqual(after - before, protected - before)
        q = len(after - before)
        runs = sum(
            i - 1 not in protected or times[i] - times[i - 1] > GAP for i in protected
        )
        for m in range(1, 8):

            def count(kept):
                return sum(
                    all(j in kept for j in range(i - m + 1, i + 1))
                    and all(
                        times[j] - times[j - 1] <= GAP for j in range(i - m + 2, i + 1)
                    )
                    for i in range(m - 1, n)
                )

            lower = len(protected) - (m - 1) * runs
            self.assertEqual(count(protected), lower)
            self.assertGreaterEqual(count(after), lower)
            self.assertLessEqual(abs(count(after) - count(before)), m * q)
