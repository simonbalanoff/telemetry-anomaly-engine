"""Scalar streaming comparators and one-factor variants for the transfer study."""

from collections import deque
from replacement_recorder import GAP, ReplacementRecorder, interpolation, keep_best
from matched_capture import LinearErrorRecorder
from retention.recorder import Recorder, Reason


class Delta(Recorder):
    def __init__(self, config, sigma):
        self.scale = sigma[0]
        super().__init__("threshold", config)

    def _reset(self):
        super()._reset()
        self.anchor = None

    def _raw_policy(self, sample, score):
        x = sample.values[0]
        if (
            self.anchor is None
            or abs(x - self.anchor) / self.scale >= self.config.threshold
        ):
            if self._emit(
                sample, Reason.TRIGGER, self.config.raw_capacity - len(self._records)
            ):
                self.anchor = x


class Squish(Recorder):
    """Single-series windowed SQUISH with additive priority propagation."""

    def __init__(self, config, sigma):
        self.sigma = sigma
        super().__init__("uniform", config)

    def _reset(self):
        super()._reset()
        self.vertices = []
        self.cost = []

    def _raw_policy(self, sample, score):
        v, p = self.vertices, self.cost
        v.append(sample)
        p.append(0.0)
        if len(v) >= 3:
            p[-2] += interpolation(*v[-3:], self.sigma)
        if len(v) > self.config.raw_capacity:
            if len(v) == 2:
                v.pop()
                p.pop()
                return
            i = min(range(len(v) - 2, 0, -1), key=p.__getitem__)
            p[i - 1] += p[i]
            p[i + 1] += p[i]
            del v[i], p[i]

    def finish(self):
        for x in self.vertices:
            self._emit(x, Reason.BACKGROUND, 1)
        return super().finish()


class WindowPolicy(Recorder):
    """Window and residual pools with configurable selection at epoch close."""

    def __init__(
        self,
        config,
        sigma,
        *,
        width=7,
        fraction=60,
        rank="sum",
        share=True,
        tail="points"
    ):
        if width < 3 or width % 2 == 0 or not 0 <= fraction <= 100:
            raise ValueError("Invalid width or quota")
        self.width, self.rank, self.share, self.tail = width, rank, share, tail
        self.sigma = sigma
        self.k = config.raw_capacity
        self.m = max(1, self.k // 10)
        self.limit = min(self.k - self.m, max(width, self.k * fraction // 100))
        super().__init__("adaptive", config)

    def _reset(self):
        super()._reset()
        self.ring = deque(maxlen=self.width)
        self.points, self.windows = [], []
        self.coverage, self.periodic = {}, {}

    def _raw_policy(self, sample, score):
        self.coverage.setdefault(self._sample_slot(sample, self.m), sample)
        if self.tail == "periodic":
            self.periodic.setdefault(self._sample_slot(sample, self.k), sample)
        if self.ring and sample.timestamp_us - self.ring[-1][0].timestamp_us > GAP:
            self.ring.clear()
        self.ring.append((sample, score))
        r = self.ring
        if len(r) >= 3 and self.tail == "points":
            b = r[-2][0]
            error = interpolation(r[-3][0], b, sample, self.sigma)
            keep_best(self.points, (error, -b.timestamp_us, b), self.k)
        if len(r) == self.width:
            i = self.width // 2
            center, g = r[i]
            if g >= self.config.threshold:
                e = interpolation(r[i - 1][0], center, r[i + 1][0], self.sigma)
                priority = {"change": g, "residual": e, "sum": g + e, "early": 0}[
                    self.rank
                ]
                keep_best(
                    self.windows,
                    (priority, -center.timestamp_us, tuple(x for x, _ in r)),
                    self.k,
                )

    def finish(self):
        for x in self.coverage.values():
            self._emit(x, Reason.BACKGROUND, 1)
        protected = set()
        spent = 0
        for _, _, window in sorted(self.windows, reverse=True):
            stamps = {x.timestamp_us for x in window}
            extra = len(stamps - protected) if self.share else self.width
            if spent + extra > self.limit:
                continue
            spent += extra
            protected.update(stamps)
            for x in window:
                self._emit(x, Reason.TRIGGER, 1)
        tail = (
            (x for _, _, x in sorted(self.points, reverse=True))
            if self.tail == "points"
            else self.periodic.values()
        )
        for x in tail:
            self._emit(x, Reason.BACKGROUND, self.k - len(self._records))
        return super().finish()


def policies(config, sigma, development):
    def windows(**kw):
        return WindowPolicy(config, sigma, **kw)

    arms = dict(
        hybrid=ReplacementRecorder(config, sigma),
        linear=LinearErrorRecorder(config, sigma),
        snapshots=windows(fraction=100, tail="none"),
        squish=Squish(config, sigma),
        blocks=windows(rank="early", tail="periodic"),
        delta=Delta(config, sigma),
        uniform=Recorder("uniform", config),
    )
    if development:
        arms.update(
            width3=windows(width=3),
            width5=windows(width=5),
            width11=windows(width=11),
            quota30=windows(fraction=30),
            quota90=windows(fraction=90),
            change=windows(rank="change"),
            residual=windows(rank="residual"),
            early=windows(rank="early"),
            no_share=windows(share=False),
            no_coverage=ReplacementRecorder(config, sigma, coverage=False),
            no_context=ReplacementRecorder(config, sigma, context=False),
        )
    return arms
