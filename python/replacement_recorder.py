"""Causal bounded selection with optional protected context and temporal coverage."""

from collections import deque
from heapq import heappush, heappushpop
from math import isfinite

from retention.codec import RawRecord
from retention.recorder import Reason, Recorder

GAP = 150_000_000


def keep_best(heap, entry, capacity):
    if len(heap) < capacity:
        heappush(heap, entry)
    else:
        heappushpop(heap, entry)


def interpolation(a, b, c, sigma):
    fraction = (b.timestamp_us - a.timestamp_us) / (c.timestamp_us - a.timestamp_us)
    return max(
        abs(y - (x + fraction * (z - x))) / scale
        for x, y, z, scale in zip(a.values, b.values, c.values, sigma, strict=True)
    )


class ReplacementRecorder(Recorder):
    """Keep high-error points available until the hour closes.

    With K raw slots, retain one observation in each occupied time stratum
    (max(1,K//10) strata), then whole high-priority contexts within a 60% quota (minimum one
    window when space allows).
    Unused capacity goes to ranked individual points. All candidates are
    bounded by K, independent of the number of observations in the hour.
    """

    def __init__(
        self, config, sigma, *, coverage=True, context=True, rank_context=True
    ):
        self.sigma = tuple(float(s) for s in sigma)
        if len(self.sigma) != config.channels or not all(
            isfinite(s) and s > 0 for s in self.sigma
        ):
            raise ValueError("Expected finite positive channel scales")
        self.k = config.raw_capacity
        self.strata = max(1, self.k // 10) if coverage else 0
        self.context_slots = (
            min(self.k - self.strata, max(7, 3 * self.k // 5)) if context else 0
        )
        self.rank_context = rank_context
        super().__init__("adaptive", config)

    def _reset(self):
        super()._reset()
        self.ring = deque(maxlen=7)
        self.points = []
        self.windows = []
        self.coverage = {}

    def _raw_policy(self, sample, score):
        if self.strata:
            slot = self._sample_slot(sample, self.strata)
            self.coverage.setdefault(slot, sample)
        if self.ring and sample.timestamp_us - self.ring[-1][0].timestamp_us > GAP:
            self.ring.clear()
        self.ring.append((sample, score))
        if len(self.ring) < 3:
            return
        a, b, c = (self.ring[i][0] for i in (-3, -2, -1))
        error = interpolation(a, b, c, self.sigma)
        keep_best(self.points, (error, -b.timestamp_us, b), self.k)
        if len(self.ring) == 7 and self.context_slots >= 7:
            center, change = self.ring[3]
            if change >= self.config.threshold:
                local = interpolation(
                    self.ring[2][0], center, self.ring[4][0], self.sigma
                )
                priority = change + local if self.rank_context else 0
                keep_best(
                    self.windows,
                    (priority, -center.timestamp_us, tuple(x for x, _ in self.ring)),
                    self.k,
                )

    def finish(self):
        if self._epoch is None:
            return None
        for x in self.coverage.values():
            self._emit(x, Reason.BACKGROUND, self.k - len(self._records))
        protected = set()
        for _, _, window in sorted(self.windows, reverse=True):
            stamps = {x.timestamp_us for x in window}
            if len(protected | stamps) > self.context_slots:
                continue
            protected.update(stamps)
            for i, x in enumerate(window):
                reason = (
                    Reason.TRIGGER
                    if i == 3
                    else (Reason.PRE_TRIGGER if i < 3 else Reason.POST_TRIGGER)
                )
                prev = self._records.get(x.timestamp_us)
                self._records[x.timestamp_us] = RawRecord(
                    x, int(reason) | (prev.reason if prev else 0)
                )
        for _, _, x in sorted(self.points, reverse=True):
            if len(self._records) == self.k:
                break
            self._emit(x, Reason.BACKGROUND, self.k - len(self._records))
        return super().finish()


class RankedControl(Recorder):
    """Identical qualification and scores, with first-K or best-K admission."""

    def __init__(self, config, sigma, *, linear, cutoff, replace):
        self.linear = linear
        self.sigma = tuple(sigma)
        self.cutoff = cutoff
        self.replace = replace
        self.k = config.raw_capacity
        super().__init__("threshold", config)

    def _reset(self):
        super()._reset()
        self.candidates = []
        self.a = self.b = None

    def _raw_policy(self, sample, score):
        if self.linear:
            a, b, c = self.a, self.b, sample
            self.a, self.b = b, c
            if (
                a is None
                or max(c.timestamp_us - b.timestamp_us, b.timestamp_us - a.timestamp_us)
                > GAP
            ):
                return
            sample = b
            score = interpolation(a, b, c, self.sigma)
        if score >= self.cutoff:
            priority = score if self.replace else 0
            keep_best(self.candidates, (priority, -sample.timestamp_us, sample), self.k)

    def finish(self):
        self._records = {
            x.timestamp_us: RawRecord(x, int(Reason.TRIGGER))
            for _, _, x in self.candidates
        }
        return super().finish()
