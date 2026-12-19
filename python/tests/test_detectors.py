from types import SimpleNamespace
import unittest
import numpy as np

from evaluate_flatlines import MAX_GAP, run_age
from evaluate_detectors import measure, summarize
from persistent_detector import calibrate, complete_windows, persistent_scores


class FlatlineTests(unittest.TestCase):
    def test_change_gap_and_exclusion_reset_age(self):
        times = np.array([0, 1, 2, 3, 4, 5, 6, MAX_GAP + 7, MAX_GAP + 8])
        values = np.zeros((9, 2))
        values[2:, 1] = 1.0
        clean = np.ones(9, dtype=bool)
        clean[4] = False
        np.testing.assert_array_equal(
            run_age(times, values, clean), [0, 1, 0, 1, 0, 0, 1, 0, 1]
        )
        self.assertFalse(clean[4])
        self.assertTrue(clean[0])


class PersistenceTests(unittest.TestCase):
    def test_one_spike_is_insufficient_and_future_is_unused(self):
        errors = np.array([np.nan, 0, 10, 0, 0, 8, 0, 0, 0, 0])
        scores = persistent_scores(errors)
        self.assertTrue(np.isnan(scores[:4]).all())
        np.testing.assert_array_equal(scores[4:], [0, 8, 0, 0, 0, 0])
        np.testing.assert_array_equal(scores[:6], persistent_scores(errors[:6]))
        errors[4] = np.nan
        self.assertTrue(np.isnan(persistent_scores(errors)[4:8]).all())

    def test_matches_direct_window_sort(self):
        scores = np.random.default_rng(42).normal(size=100)
        expected = [sorted(scores[i - 3 : i + 1])[-2] for i in range(3, len(scores))]
        np.testing.assert_array_equal(persistent_scores(scores)[3:], expected)

    def test_missing_endpoint_invalidates_all_overlapping_windows(self):
        kept = np.ones(12, dtype=bool)
        kept[5] = False
        np.testing.assert_array_equal(
            np.flatnonzero(complete_windows(kept, 5)), [4, 10, 11]
        )
        self.assertFalse(complete_windows(kept[:3], 5).any())

    def test_excluded_training_and_evaluation_do_not_leak(self):
        forecast = SimpleNamespace(
            training_end_us=10, quantile=0.999, scores=lambda t, x: x
        )
        times = np.arange(15)
        values = np.arange(15, dtype=float)
        clean = np.ones(15, dtype=bool)
        clean[5] = False
        values[5:] = 1e9
        self.assertEqual(calibrate(forecast, times, values, clean), (3.0, 1))
        with self.assertRaises(ValueError):
            calibrate(forecast, times, values, ~clean)

    def test_episode_gap_and_first_delay(self):
        times = np.array([0, 300, 601, 610, 620, 630]) * 1_000_000
        case = SimpleNamespace(
            event_id="fault", start_us=605_000_000, indices=np.array([3, 4, 5])
        )
        available = np.array([True, True, True, False, True, True])
        result = measure(
            times, [case], times < 605_000_000, available, np.ones(6, dtype=bool)
        )
        self.assertEqual(result["normal_episodes"], 2)
        self.assertEqual(result["first_hit_delay_us"], {"fault": 15_000_000})
        self.assertEqual(result["event_positive"], {"fault": 2})

    def test_group_repetitions_do_not_inflate_fault_counts(self):
        metrics = dict(
            first_hit_delay_us={"shared": 0},
            normal_scorable=20,
            normal_positive=2,
            normal_episodes=1,
        )
        group = dict(
            eligible={"shared": 10, "missed": 5},
            policies={"full": dict(detectors={"ar1": metrics})},
        )
        summary = summarize({1: group, 2: group, 3: {"error": "misaligned"}})
        self.assertEqual(summary["eligible"], ["missed", "shared"])
        row = summary["policies"]["full"]["detectors"]["ar1"]
        self.assertEqual(row["hits"], ["shared"])
        self.assertEqual(row["normal_episodes"], 2)
