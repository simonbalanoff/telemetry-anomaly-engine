"""Post-study replay with byte-for-byte validation against frozen controls."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from hashlib import sha256
import json
from math import ceil
from pathlib import Path
from types import SimpleNamespace

import numpy as np

from evaluate_detectors import measure
from matched_capture import SwingingDoorRecorder, LinearErrorRecorder, fill_packets
from persistent_detector import complete_windows, persistent_scores
from qualify_opssat import read_segments, fit_channel, CUTOFF
from replacement_recorder import GAP, ReplacementRecorder, RankedControl
from report_opssat import inspect_run, RESULTS, CAPS
from retention.burst import BurstRecorder
from retention.codec import Sample, decode_packet
from retention.native_model import causal_capture_scores
from retention.randomized import RandomizedRecorder
from retention.recorder import RecorderConfig, Recorder

SEEDS = tuple(range(10))


def receiver_scores(t, x, model):
    ar = model.scores(t, x)
    level = np.abs((x[:, 0] - model.mean[0]) / model.sigma[0])
    shift = np.full(len(t), np.nan)
    if len(t) >= 5:
        w = np.lib.stride_tricks.sliding_window_view(x[:, 0], 5)
        shift[4:] = np.abs(w[:, :3].mean(axis=1) - w[:, 3:].mean(axis=1))
        shift[~complete_windows(np.isfinite(ar), 4)] = np.nan
    return {
        "ar1": (ar, 2),
        "level": (level, 1),
        "shift": (shift, 5),
        "persistent": (persistent_scores(ar), 5),
    }


def calibrate(train, model):
    t = train.us.to_numpy()
    x = train.value.to_numpy()[:, None]
    clean = train.anomaly.to_numpy() == 0
    limits = {}
    for name, (scores, width) in receiver_scores(t, x, model).items():
        valid = complete_windows(clean, width) & np.isfinite(scores)
        limits[name] = float(np.quantile(scores[valid], 0.999))
    if limits["ar1"] != model.threshold:
        raise ValueError("Forecast calibration changed")
    dt = np.diff(t)
    valid = complete_windows(clean, 3)[2:] & (dt[:-1] <= GAP) & (dt[1:] <= GAP)
    v = x[:, 0]
    error = (
        np.abs(v[1:-1] - (v[:-2] + dt[:-1] / (t[2:] - t[:-2]) * (v[2:] - v[:-2])))
        / model.sigma[0]
    )
    cutoff = float(np.nextafter(np.quantile(error[valid], 0.999), np.inf))
    return limits, cutoff


def policies(config, sigma, cutoff):
    return dict(
        uniform=Recorder("uniform", config),
        threshold=Recorder("threshold", config),
        swinging_door=SwingingDoorRecorder(config, sigma),
        linear_error=LinearErrorRecorder(config, sigma),
        periodic_pairs=BurstRecorder(replace(config, background_fraction=1.0)),
        singleton=Recorder("adaptive", config),
        paired=BurstRecorder(config),
        diff_best=RankedControl(
            config, sigma, linear=False, cutoff=config.threshold, replace=True
        ),
        diff_top=RankedControl(config, sigma, linear=False, cutoff=0, replace=True),
        linear_first=RankedControl(
            config, sigma, linear=True, cutoff=cutoff, replace=False
        ),
        linear_best=RankedControl(
            config, sigma, linear=True, cutoff=cutoff, replace=True
        ),
        hybrid=ReplacementRecorder(config, sigma),
        no_context=ReplacementRecorder(config, sigma, context=False),
        no_coverage=ReplacementRecorder(config, sigma, coverage=False),
        first_context=ReplacementRecorder(config, sigma, rank_context=False),
    )


def capture(t, x, diff, config, sigma, cutoff, seeds):
    # Only the reservoir and completion order vary by seed. Share the
    # deterministic selections, then encode and validate every finished arm.
    arms = policies(config, sigma, cutoff)
    reservoirs = {s: RandomizedRecorder("reservoir", config, s) for s in seeds}
    names = [*arms, "reservoir"]
    masks = {s: {k: np.zeros(len(t), bool) for k in names} for s in seeds}
    hashes = {s: {k: sha256() for k in names} for s in seeds}
    exhausted = {}
    trigger_slots = config.raw_capacity - ceil(
        config.raw_capacity * config.background_fraction
    )
    bins = t // config.epoch_us
    edges = np.r_[0, np.flatnonzero(np.diff(bins)) + 1, len(t)]
    total = 0
    for left, right in zip(edges[:-1], edges[1:]):
        start = int(bins[left]) * config.epoch_us
        for index in range(left, right):
            sample = Sample(int(t[index]), tuple(x[index]), config.binary64)
            for rec in arms.values():
                rec.observe(sample, diff[index])
            if arms["paired"]._trigger_used == trigger_slots:
                exhausted.setdefault(start, int(t[index]))
            for rec in reservoirs.values():
                rec.observe(sample)
        base = {k: rec.finish() for k, rec in arms.items()}
        size = None
        for seed, reservoir in reservoirs.items():
            for name, packet in fill_packets(
                dict(base, reservoir=reservoir.finish()), seed
            ):
                data = packet.encode()
                if size is None:
                    size = len(data)
                if len(data) != size or size > config.budget_bytes:
                    raise ValueError("Unequal cost")
                decoded = decode_packet(data)
                if decoded.start_us != start or len(decoded.records) != min(
                    right - left, config.raw_capacity
                ):
                    raise ValueError("Bad epoch or occupancy")
                stamps = [r.sample.timestamp_us for r in decoded.records]
                indices = np.searchsorted(t, stamps)
                if (
                    np.any(indices >= right)
                    or not np.array_equal(t[indices], stamps)
                    or not np.array_equal(
                        x[indices], [r.sample.values for r in decoded.records]
                    )
                ):
                    raise ValueError("Decoded evidence differs from source")
                hashes[seed][name].update(data)
                masks[seed][name][indices] = True
        total += size
    return masks, hashes, exhausted, total


def run_channel(rows, reference, out):
    out.mkdir()
    train = rows[rows.us < CUTOFF]
    model, trigger = fit_channel(train, out)
    limits, cutoff = calibrate(train, model)
    if model.to_dict() != reference["forecast"] or trigger != reference["trigger"]:
        raise ValueError("Training mismatch")
    test = rows[rows.us >= CUTOFF].reset_index(drop=True)
    t = test.us.to_numpy()
    x = test.value.to_numpy()[:, None]
    diff = causal_capture_scores(t, x, model.sigma)
    scores = receiver_scores(t, x, model)
    cases = [
        SimpleNamespace(
            event_id=str(s), start_us=int(g.us.iloc[0]), indices=g.index.to_numpy()
        )
        for s, g in test[test.anomaly == 1].groupby("segment")
    ]
    normal = test.anomaly.to_numpy() == 0
    full = {
        k: measure(t, cases, normal, np.isfinite(v), v > limits[k])
        for k, (v, w) in scores.items()
    }
    if full["ar1"] != reference["full"]:
        raise ValueError("Receiver mismatch")
    report = dict(
        full=full, thresholds=limits, trigger=trigger, linear_cutoff=cutoff, caps={}
    )
    for cap in CAPS:
        config = RecorderConfig(
            channels=1, binary64=True, budget_bytes=cap, threshold=trigger
        )
        masks, hashes, exhausted, total = capture(
            t, x, diff, config, model.sigma, cutoff, SEEDS
        )
        first = {
            c.event_id: c.start_us + full["ar1"]["first_hit_delay_us"][c.event_id]
            for c in cases
            if c.event_id in full["ar1"]["first_hit_delay_us"]
        }
        after = [
            k
            for k, v in first.items()
            if exhausted.get(v // config.epoch_us * config.epoch_us, v) < v
        ]
        cap_result = dict(
            bytes=total, exhausted_hours=len(exhausted), after=after, runs={}
        )
        for seed in SEEDS:
            cost = reference["runs"][f"{cap}-{seed}"]["costs"]
            if total != cost["bytes_per_policy"] or any(
                hashes[seed][name].hexdigest() != digest
                for name, digest in cost["stream_sha256"].items()
            ):
                raise ValueError(f"Frozen packet mismatch {cap} {seed}")
            run = {}
            for name, mask in masks[seed].items():
                support = {w: complete_windows(mask, w) for w in (1, 2, 5)}
                arm = {}
                for receiver, (v, w) in scores.items():
                    m = measure(
                        t,
                        cases,
                        normal,
                        support[w] & np.isfinite(v),
                        v > limits[receiver],
                    )
                    arm[receiver] = dict(
                        hits=sorted(m["first_hit_delay_us"]),
                        episodes=m["normal_episodes"],
                        normal_scorable=m["normal_scorable"],
                        event_positive=sum(m["event_positive"].values()),
                    )
                run[name] = dict(
                    receivers=arm,
                    sha256=hashes[seed][name].hexdigest(),
                    windows=int(support[5].sum()),
                )
            cap_result["runs"][seed] = run
        report["caps"][cap] = cap_result
        print(out.name, cap, flush=True)
    (out / "results.json").write_text(json.dumps(report, allow_nan=False) + "\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, default=Path("data/opssat-ad/segments.csv")
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    _, channels = inspect_run(RESULTS / "opssat-v1")
    df = read_segments(args.source)
    args.output.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = [
            pool.submit(run_channel, df[df.channel == name], ref, args.output / name)
            for name, ref in channels.items()
        ]
        for job in jobs:
            job.result()


if __name__ == "__main__":
    main()
