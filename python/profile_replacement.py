"""Host-only cost of selection and epoch finalization on one stream."""

import argparse
import gc
import json
import platform
from pathlib import Path
from statistics import median
from time import perf_counter
import tracemalloc

from matched_capture import LinearErrorRecorder, fill_packets
from qualify_opssat import CUTOFF, read_segments
from replacement_recorder import ReplacementRecorder
from report_opssat import RESULTS, inspect_run
from retention.burst import BurstRecorder
from retention.codec import Sample
from retention.native_model import causal_capture_scores
from retention.randomized import RandomizedRecorder
from retention.recorder import RecorderConfig


def replay(create, config, stream):
    recorder = create()
    reservoir = RandomizedRecorder("reservoir", config, 0)

    def cost(packet, pool):
        return len(
            dict(fill_packets({"reservoir": pool, "selected": packet}, 0))[
                "selected"
            ].encode()
        )

    total = 0
    for x, score in stream:
        packet = recorder.observe(x, score)
        pool = reservoir.observe(x)
        if packet is not None:
            total += cost(packet, pool)
    return total + cost(recorder.finish(), reservoir.finish())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, default=Path("data/opssat-ad/segments.csv")
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    df = read_segments(args.source)
    _, channels = inspect_run(RESULTS / "opssat-v1")
    name = "CADC0872"
    rows = df[(df.us >= CUTOFF) & (df.channel == name)]
    t = rows.us.to_numpy()
    x = rows.value.to_numpy()[:, None]
    sigma = channels[name]["forecast"]["sigma"]
    config = RecorderConfig(
        channels=1, binary64=True, threshold=channels[name]["trigger"]
    )
    stream = [
        (Sample(int(ts), tuple(row), True), score)
        for ts, row, score in zip(t, x, causal_capture_scores(t, x, sigma))
    ]
    result = dict(
        channel=name,
        observations=len(stream),
        python=platform.python_version(),
        platform=platform.platform(),
        policies={},
    )
    for policy, create in dict(
        paired=lambda: BurstRecorder(config),
        linear_error=lambda: LinearErrorRecorder(config, sigma),
        hybrid=lambda: ReplacementRecorder(config, sigma),
    ).items():
        size = replay(create, config, stream)
        if size != channels[name]["runs"]["1024-0"]["costs"]["bytes_per_policy"]:
            raise ValueError("Byte count changed")
        times = []
        for _ in range(5):
            start = perf_counter()
            replay(create, config, stream)
            times.append(perf_counter() - start)
        gc.collect()
        tracemalloc.start()
        replay(create, config, stream)
        _, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        result["policies"][policy] = dict(
            seconds=times,
            observations_per_second=len(stream) / median(times),
            peak_traced_bytes=peak,
            encoded_bytes=size,
        )
    with args.output.open("x") as f:
        json.dump(result, f, indent=2)
        f.write("\n")


if __name__ == "__main__":
    main()
