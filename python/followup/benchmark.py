"""Single-process CPU and separately traced Python allocation benchmark."""

import gc
import platform
import statistics
import tracemalloc
from time import process_time_ns
import pandas as pd
from retention.codec import Sample
from retention.recorder import RecorderConfig
from replacement_recorder import ReplacementRecorder
from followup.fast import FastRecorder
from followup.study import OUT


def run(cls, cfg, n):
    start = process_time_ns()
    rec = cls(cfg, [1.0])
    for i in range(n):
        # Equal scores on disjoint candidate centers fill the protected quota.
        rec.observe(Sample(i, (float(i % 7),), True), 10 if i % 7 == 3 else 0)
    close = process_time_ns()
    packet = rec.finish()
    end = process_time_ns()
    return (end - start) / 1e6, (end - close) / 1e6, packet.encode()


def benchmark():
    rows = []
    for k in (11, 49, 256, 1024, 4096):
        cfg = RecorderConfig(channels=1, binary64=True, budget_bytes=34 + 20 * k)
        n = 7 * k
        classes = [ReplacementRecorder, FastRecorder]
        ref = run(classes[0], cfg, n)[2]
        times = {cls: [] for cls in classes}
        for i in range(10):
            for cls in classes[:: 1 if i % 2 == 0 else -1]:
                total, close, raw = run(cls, cfg, n)
                if raw != ref:
                    raise ValueError("Output changed")
                if i:
                    times[cls].append((total, close))
        for cls in classes:
            gc.collect()
            tracemalloc.start()
            run(cls, cfg, n)
            peak = tracemalloc.get_traced_memory()[1]
            tracemalloc.stop()
            total, close = map(statistics.median, zip(*times[cls]))
            rows.append(
                dict(
                    slots=k,
                    samples=n,
                    policy=cls.__name__,
                    cpu_ms=total,
                    close_ms=close,
                    peak_bytes=peak,
                    python=platform.python_version(),
                    machine=platform.machine(),
                )
            )
    return pd.DataFrame(rows)


if __name__ == "__main__":
    table = benchmark()
    print(table.to_string(index=False))
    table.to_csv(OUT / "performance.csv", index=False)
