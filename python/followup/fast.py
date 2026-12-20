"""Optimized epoch close for the transfer recorder. Keep the locked source intact."""

from replacement_recorder import ReplacementRecorder
from retention.recorder import Recorder, Reason
from retention.codec import RawRecord


class FastRecorder(ReplacementRecorder):
    def finish(self):
        if self._epoch is None:
            return None
        for x in self.coverage.values():
            self._emit(x, Reason.BACKGROUND, self.k - len(self._records))
        protected = set()
        for _, _, window in sorted(self.windows, reverse=True):
            new = {x.timestamp_us for x in window if x.timestamp_us not in protected}
            if len(protected) + len(new) > self.context_slots:
                continue
            protected.update(new)
            for i, x in enumerate(window):
                flag = (
                    Reason.PRE_TRIGGER
                    if i < 3
                    else Reason.TRIGGER if i == 3 else Reason.POST_TRIGGER
                )
                previous = self._records.get(x.timestamp_us)
                self._records[x.timestamp_us] = RawRecord(
                    x, int(flag) | (previous.reason if previous else 0)
                )
        for _, _, x in sorted(self.points, reverse=True):
            if len(self._records) == self.k:
                break
            self._emit(x, Reason.BACKGROUND, self.k - len(self._records))
        return Recorder.finish(self)
