"""Post-hoc timing, input cadence and loss diagnostics, independent of the frozen result."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import tempfile

import numpy as np

from run_replacement import calibrate, capture, receiver_scores
from qualify_opssat import CUTOFF, fit_channel, read_segments
from report_opssat import check, RESULTS, inspect_run
from retention.native_model import causal_capture_scores
from retention.recorder import RecorderConfig
from persistent_detector import complete_windows

SELECTED = ("paired", "hybrid", "linear_error")


def probe(rows, reference, phase):
    train = rows[rows.us < CUTOFF]
    test = rows[rows.us >= CUTOFF]
    if phase is not None:
        train = train.iloc[phase::2]
        test = test.iloc[phase::2]
    with tempfile.TemporaryDirectory() as tmp:
        model, trigger = fit_channel(train, Path(tmp))
    limits, cutoff = calibrate(train, model)
    t = test.us.to_numpy()
    x = test.value.to_numpy()[:, None]
    diff = causal_capture_scores(t, x, model.sigma)
    config = RecorderConfig(channels=1, binary64=True, threshold=trigger)
    masks, hashes, exhausted, cost = capture(
        t, x, diff, config, model.sigma, cutoff, [0]
    )
    if phase is None:
        for name, h in reference["runs"]["1024-0"]["costs"]["stream_sha256"].items():
            check(hashes[0][name].hexdigest() == h, "Baseline drift")
    signals = receiver_scores(t, x, model)
    ids = test.segment.to_numpy()
    anomaly = test.anomaly.to_numpy() == 1

    def events(mask):
        return set(ids[anomaly & mask])

    result = {"bytes": cost, "eligible": len(events(anomaly)), "tests": {}}
    if phase is None:
        positive = signals["ar1"][0] > limits["ar1"]
        pairs = complete_windows(masks[0]["paired"], 2)
        missed = events(positive) - events(positive & pairs)
        epoch = t // config.epoch_us * config.epoch_us
        late = np.array([exhausted.get(int(e), int(v)) < v for e, v in zip(epoch, t)])
        blocked = (
            positive & late & (diff >= trigger) & np.r_[False, epoch[1:] == epoch[:-1]]
        )
        result["missed"] = sorted(map(int, missed))
        result["blocked"] = sorted(map(int, events(blocked) & missed))
        result["absent_endpoint"] = sorted(
            map(int, events(blocked & ~masks[0]["paired"]) & missed)
        )
    for detector, (v, width) in signals.items():
        positive = v > limits[detector]
        full = events(positive)
        for loss in ([0, 5, 20] if phase is None else [0]):
            for seed in range(10 if loss else 1):
                # Common deletion mask per channel and replicate, nested loss rates.
                rng = np.random.default_rng([seed, int(test.channel.iloc[0][-4:])])
                arrived = rng.random(len(t)) >= loss / 100
                hits = {
                    policy: len(
                        events(
                            positive
                            & complete_windows(masks[0][policy] & arrived, width)
                        )
                    )
                    for policy in SELECTED
                }
                result["tests"][f"{detector}-{loss}-{seed}"] = dict(
                    full=len(full), **hits
                )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, default=Path("data/opssat-ad/segments.csv")
    )
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    df = read_segments(args.source)
    _, archive = inspect_run(RESULTS / "opssat-v1")
    with ProcessPoolExecutor(4) as pool:
        jobs = {
            f"{name}-{phase}": pool.submit(probe, df[df.channel == name], ref, phase)
            for phase in [None, 0, 1]
            for name, ref in archive.items()
        }
        data = {k: j.result() for k, j in jobs.items()}
    with args.output.open("x") as out:
        json.dump(data, out, indent=2, allow_nan=False)
        out.write("\n")


if __name__ == "__main__":
    main()
