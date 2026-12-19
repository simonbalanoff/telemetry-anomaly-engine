import io
from pathlib import Path
import struct
import tempfile
import unittest

import numpy as np

from retention.codec import Packet, RawRecord, Sample, decode_packet
from retention.forecast import fit_forecast
from retention.native_model import fit_native_model
from retention.recorder import Recorder, RecorderConfig
from retention.stream import read_packets
from run_group_pilot import capture, decode, training_threshold
from retention.coverage import CoverageRecorder


class ChannelWidthTests(unittest.TestCase):
    def test_six_channel_bytes_unchanged(self):
        sample = Sample(1, tuple(range(6)))
        actual = Packet(0, 10, 100, (RawRecord(sample),)).encode()
        self.assertEqual(
            actual,
            struct.pack(
                "<4sHHqQIIBBHq6f", b"TAER", 1, 32, 0, 10, 100, 1, 1, 0, 32, 1, *range(6)
            ),
        )

    def test_width_and_budget(self):
        for width in (2, 3, 6, 8):
            config = RecorderConfig(channels=width, epoch_us=100, budget_bytes=256)
            for policy in Recorder.POLICIES:
                recorder = Recorder(policy, config)
                for t in range(100):
                    recorder.observe(Sample(t, (float(t),) * width), 7)
                packet = recorder.finish()
                data = packet.encode()
                self.assertLessEqual(len(data), 256)
                self.assertEqual(list(read_packets(io.BytesIO(data))), [packet])
                if policy == "uniform":
                    self.assertEqual(len(packet.records), config.raw_capacity)
        self.assertEqual(RecorderConfig(channels=3).raw_capacity, 41)

    def test_malformed_width(self):
        sample = Sample(1, (1.0, 2.0, 3.0))
        with self.assertRaises(ValueError):
            Recorder("adaptive", RecorderConfig()).observe(sample)
        with self.assertRaises(ValueError):
            Packet(0, 10, 100, (RawRecord(sample),)).encode()
        data = Packet(0, 10, 100, (RawRecord(sample),), 3).encode()
        for width in (0, 2, 6, 65535):
            with self.assertRaises(ValueError):
                decode_packet(data[:32] + struct.pack("<H", width) + data[34:])
        with self.assertRaises(ValueError):
            list(read_packets(io.BytesIO(data[:33])))

    def test_fit_and_replay(self):
        times = np.arange(200)
        with tempfile.TemporaryDirectory() as tmp:
            for width in (2, 3, 6):
                path = Path(tmp) / str(width)
                path.mkdir()
                x = np.random.default_rng(1).normal(size=(200, width)).astype("<f4")
                model = fit_native_model(times, x, [], 100, path / "scores.npy")
                self.assertEqual(model.basis.shape, (width, min(3, width - 1)))
                threshold = training_threshold(times, x, [], model)
                changed = x.copy()
                changed[100:] *= 100
                self.assertEqual(training_threshold(times, changed, [], model), threshold)
                forecast = fit_forecast(times, x, [], model, path)
                self.assertEqual(forecast.training_pairs, 99)
                self.assertTrue(np.isfinite(forecast.scores(times, x)[1:]).all())
                config = RecorderConfig(channels=width, epoch_us=100)
                coverage = CoverageRecorder(config, model.mean, model.sigma)
                coverage.observe(Sample(0, tuple(x[0])))
                self.assertEqual(coverage.finish().channels, width)
                for policy in capture(times, x, np.zeros(200), config, path, 1.0):
                    mask = decode(path / f"{policy}.bin", times, x, config)
                    self.assertEqual(bool(mask.any()), policy != "threshold")
