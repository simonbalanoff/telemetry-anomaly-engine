"""Equal-cost causal capture with a shared bounded reservoir per policy comparison."""

from dataclasses import replace
from heapq import heappush, heappushpop
import random

from retention.burst import BurstRecorder
from retention.codec import RawRecord, Sample
from retention.randomized import RandomizedRecorder
from retention.recorder import Recorder, Reason


class SwingingDoorRecorder(Recorder):
    """Capped swinging-door trend compression, emitting original vertices only."""

    def __init__(self, config, sigma):
        self.tolerance = tuple(0.01 * float(s) for s in sigma)
        if len(self.tolerance) != config.channels or min(self.tolerance) <= 0:
            raise ValueError("Expected positive training scales per channel")
        super().__init__("uniform", config)

    def _reset(self):
        super()._reset()
        self.anchor = self.previous = None

    def _start(self, sample):
        self.anchor = sample
        self.bounds = [(-float("inf"), float("inf"))] * self.config.channels
        self._emit(
            sample, Reason.PERIODIC, self.config.raw_capacity - len(self._records)
        )

    def _raw_policy(self, sample, score):
        if len(self._records) >= self.config.raw_capacity:
            return
        if (
            self.previous is None
            or sample.timestamp_us - self.previous.timestamp_us > 150_000_000
        ):
            if self.previous is not None:
                self._emit(
                    self.previous,
                    Reason.PERIODIC,
                    self.config.raw_capacity - len(self._records),
                )
            self._start(sample)
        else:
            # If a channel closes its slope interval, restart at the preceding
            # vector and use the current observation to open the next corridor.
            for attempt in range(2):
                elapsed = sample.timestamp_us - self.anchor.timestamp_us
                bounds = []
                for x, y, e, (low, high) in zip(
                    self.anchor.values, sample.values, self.tolerance, self.bounds
                ):
                    bounds.append(
                        (
                            max(low, (y - x - e) / elapsed),
                            min(high, (y - x + e) / elapsed),
                        )
                    )
                if all(lo <= hi for lo, hi in bounds):
                    self.bounds = bounds
                    break
                self._start(self.previous)
        self.previous = sample

    def finish(self):
        if self.previous is not None:
            self._emit(
                self.previous,
                Reason.PERIODIC,
                self.config.raw_capacity - len(self._records),
            )
        return super().finish()


class LinearErrorRecorder(Recorder):
    """Keep the largest local linear interpolation errors with one-sample delay."""

    def __init__(self, config, sigma):
        self.sigma = tuple(sigma)
        if len(self.sigma) != config.channels or min(self.sigma) <= 0:
            raise ValueError("Expected positive training scales per channel")
        super().__init__("uniform", config)

    def _reset(self):
        super()._reset()
        self.left = self.middle = None
        self.heap = []

    def _raw_policy(self, sample, score):
        a, b, c = self.left, self.middle, sample
        if (
            a is not None
            and max(c.timestamp_us - b.timestamp_us, b.timestamp_us - a.timestamp_us)
            <= 150_000_000
        ):
            fraction = (b.timestamp_us - a.timestamp_us) / (
                c.timestamp_us - a.timestamp_us
            )
            error = max(
                abs(y - (x + fraction * (z - x))) / s
                for x, y, z, s in zip(a.values, b.values, c.values, self.sigma)
            )
            entry = (error, -b.timestamp_us, b)
            if len(self.heap) < self.config.raw_capacity:
                heappush(self.heap, entry)
            else:
                heappushpop(self.heap, entry)
        self.left, self.middle = b, c

    def finish(self):
        self._records = {
            s.timestamp_us: RawRecord(s, int(Reason.BACKGROUND))
            for _, _, s in self.heap
        }
        return super().finish()


def fill_packets(packets, seed):
    """Complete sparse policies with the same random order of unique raw samples."""
    pool = packets["reservoir"]
    fallback = list(pool.records)
    random.Random(f"fill:{seed}:{pool.start_us}").shuffle(fallback)
    for name, packet in packets.items():
        records = {r.sample.timestamp_us: r for r in packet.records}
        if len(records) > len(fallback) or packet.start_us != pool.start_us:
            raise ValueError("Mismatched epoch or capacity")
        for record in fallback:
            if len(records) == len(fallback):
                break
            records.setdefault(record.sample.timestamp_us, record)
        yield name, replace(packet, records=tuple(records[t] for t in sorted(records)))


def matched_packets(times, values, scores, config, sigma, seed):
    recorders = {
        "reservoir": RandomizedRecorder("reservoir", config, seed),
        "uniform": Recorder("uniform", config),
        "threshold": Recorder("threshold", config),
        "swinging_door": SwingingDoorRecorder(config, sigma),
        "linear_error": LinearErrorRecorder(config, sigma),
        "periodic_pairs": BurstRecorder(replace(config, background_fraction=1.0)),
        "singleton": Recorder("adaptive", config),
        "paired": BurstRecorder(config),
    }
    for t, row, score in zip(times, values, scores, strict=True):
        sample = Sample(int(t), tuple(row), config.binary64)
        packets = {name: r.observe(sample, score) for name, r in recorders.items()}
        if packets["reservoir"] is not None:
            yield dict(fill_packets(packets, seed))
    packets = {name: r.finish() for name, r in recorders.items()}
    if packets["reservoir"] is not None:
        yield dict(fill_packets(packets, seed))
