"""Run development comparisons at identical serialized expenditure each hour."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
import hashlib
import json
from pathlib import Path

import numpy as np

from evaluate_detectors import measure
from matched_capture import matched_packets
from prepare_mission2_bundle import TRAIN_END, EVAL_END, selected_annotations
from retention.codec import decode_packet
from retention.forecast import fit_forecast, pair_evidence
from retention.native_model import fit_native_model, causal_capture_scores
from retention.partitioned_events import build_partition_cases, partition_rows
from retention.recorder import RecorderConfig
from run_group_pilot import load_group, training_threshold

BUDGETS = (256, 512, 1024, 2048)


def benchmark(times, values, scores, config, sigma, seed):
    """Score only decoded evidence. Verify exact equality separately in each hour."""
    kept = {}
    costs = []
    digests = {}
    epochs, counts = np.unique(times // config.epoch_us, return_counts=True)
    for epoch, n, packets in zip(
        epochs,
        counts,
        matched_packets(times, values, scores, config, sigma, seed),
        strict=True,
    ):
        sizes = set()
        for name, packet in packets.items():
            if name not in kept:
                kept[name] = np.zeros(len(times), dtype=bool)
                digests[name] = hashlib.sha256()
            data = packet.encode()
            digests[name].update(data)
            sizes.add(len(data))
            decoded = decode_packet(data)
            if (
                decoded.start_us != int(epoch) * config.epoch_us
                or len(decoded.records) != min(n, config.raw_capacity)
                or len(data) > config.budget_bytes
            ):
                raise ValueError("Incorrect epoch, occupancy or budget")
            stamps = [r.sample.timestamp_us for r in decoded.records]
            idx = np.searchsorted(times, stamps)
            if (
                np.any(idx >= len(times))
                or not np.array_equal(times[idx], stamps)
                or not np.array_equal(
                    values[idx], [r.sample.values for r in decoded.records]
                )
            ):
                raise ValueError("Decoded evidence differs from source")
            kept[name][idx] = True
        if len(sizes) != 1:
            raise ValueError("Policies spent different byte amounts")
        costs.append(sizes.pop())
    return kept, dict(
        active_hours=len(costs),
        bytes_per_policy=sum(costs),
        peak_bytes=max(costs),
        hourly_cost_sha256=hashlib.sha256(
            np.asarray(costs, dtype="<u4").tobytes()
        ).hexdigest(),
        stream_sha256={name: h.hexdigest() for name, h in digests.items()},
    )


def run(source, group, budget, seed, root):
    output = root / f"{budget}-{seed}"
    output.mkdir()
    names, times, values, hashes = load_group(source, group)
    rows = selected_annotations(source, names)
    training = partition_rows(rows, 0, TRAIN_END)
    model = fit_native_model(times, values, training, TRAIN_END, output / "scores.npy")
    forecast = fit_forecast(times, values, training, model, output)
    threshold = training_threshold(times, values, training, model)
    config = RecorderConfig(
        channels=len(names), budget_bytes=budget, threshold=threshold
    )
    split = np.searchsorted(times, TRAIN_END)
    times, values = times[split:], values[split:]
    scores = causal_capture_scores(times, values, model.sigma)
    masks, costs = benchmark(times, values, scores, config, model.sigma, seed)
    cases, _, normal = build_partition_cases(
        times,
        partition_rows(rows, TRAIN_END, EVAL_END),
        TRAIN_END,
        EVAL_END,
        300_000_000,
    )
    eligible = [c for c in cases if not c.censored and len(c.indices)]
    ar = forecast.scores(times, values)
    pca = model.scores(values)[:, 1]
    results = {}
    masks["full"] = np.ones(len(times), dtype=bool)
    for name, mask in masks.items():
        valid = pair_evidence(mask, np.isfinite(ar))
        results[name] = dict(
            samples=int(mask.sum()),
            pairs=int(valid.sum()),
            ar1=measure(times, eligible, normal, valid, ar > forecast.threshold),
            pca=measure(times, eligible, normal, mask, pca > model.thresholds[1]),
        )
    report = dict(
        group=group,
        channels=names,
        source_sha256=hashes,
        seed=seed,
        config=asdict(config),
        eligible=[c.event_id for c in eligible],
        costs=costs,
        results=results,
    )
    (output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    print("Verified", budget, seed, flush=True)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/ESA-Mission2"))
    parser.add_argument("--group", type=int, default=27)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--seeds", nargs="+", type=int, default=[0])
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = [
            pool.submit(run, args.source, args.group, b, s, args.output)
            for b in BUDGETS
            for s in args.seeds
        ]
        reports = [j.result() for j in jobs]
    (args.output / "matched.json").write_text(
        json.dumps(reports, indent=2, allow_nan=False) + "\n"
    )


if __name__ == "__main__":
    main()
