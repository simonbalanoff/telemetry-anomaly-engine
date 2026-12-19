"""Exploratory Mission2 replay for synchronized groups of two to six channels."""

import argparse
from contextlib import ExitStack
from dataclasses import asdict, replace
import json
from pathlib import Path
import platform

import numpy as np
import pandas as pd

from audit_mission_channels import load_trusted_channel
from dataset import sha256
from prepare_mission2_bundle import TRAIN_END, EVAL_END, selected_annotations
from retention.burst import BurstRecorder
from retention.codec import Sample
from retention.forecast import fit_forecast, pair_evidence
from retention.native_model import (
    annotation_mask,
    causal_capture_scores,
    fit_native_model,
)
from retention.partitioned_events import partition_rows, build_partition_cases
from retention.recorder import RecorderConfig, Recorder
from retention.stream import read_packets


def load_group(source, group):
    metadata = pd.read_csv(source / "channels.csv")
    rows = metadata[metadata.Group == group]
    names = sorted(rows.Channel, key=lambda name: int(name.split("_")[-1]))
    if not (
        2 <= len(names) <= 6
        and len(set(names)) == len(names)
        and rows.Target.eq("YES").all()
        and rows.Categorical.eq("NO").all()
    ):
        raise ValueError("Expected a complete numeric target group of 2–6 channels")
    hashes = {
        name: sha256(source / name)
        for name in ("channels.csv", "labels.csv", "anomaly_types.csv")
    }
    for i, name in enumerate(names):
        path = source / "channels" / f"{name}.zip"
        hashes[path.name] = sha256(path)
        series = load_trusted_channel(path, name)
        ns = series.index.as_unit("ns").asi8
        if (
            not len(ns)
            or np.any(ns < 0)
            or np.any(ns % 1000)
            or np.any(np.diff(ns) <= 0)
        ):
            raise ValueError("Expected increasing native microsecond timestamps")
        if i == 0:
            times = ns // 1000
            if not times[0] < TRAIN_END <= times[-1] < EVAL_END:
                raise ValueError("Invalid Mission2 split coverage")
            values = np.empty((len(ns), len(names)), dtype="<f4")
        elif not np.array_equal(times, ns // 1000):
            raise ValueError("Native channels are asynchronous")
        data = series.to_numpy()
        if data.dtype.kind not in "iuf":
            raise ValueError("Expected real measurements")
        values[:, i] = data
        if not np.isfinite(values[:, i]).all() or not np.array_equal(
            values[:, i].astype(data.dtype), data
        ):
            raise ValueError("Expected lossless finite binary32 measurements")
    return names, times, values, hashes


def training_threshold(times, values, training, model):
    stop = np.searchsorted(times, model.training_end_us)
    clean = ~annotation_mask(times[:stop], training)
    valid = clean[:-1] & clean[1:] & (np.diff(times[:stop]) <= 150_000_000)
    scores = causal_capture_scores(times[:stop], values[:stop], model.sigma)
    # Recorder uses >= so move past ties at the training quantile.
    return float(np.nextafter(np.quantile(scores[1:][valid], model.quantile), np.inf))


def capture(times, values, scores, config, output, calibrated, *, singleton=False):
    recorders = {p: Recorder(p, config) for p in ("uniform", "threshold", "adaptive")}
    recorders["paired"] = BurstRecorder(config)
    recorders["calibrated_paired"] = BurstRecorder(
        replace(config, threshold=calibrated)
    )
    if singleton:
        recorders["calibrated_singleton"] = Recorder(
            "adaptive", replace(config, threshold=calibrated)
        )
    with ExitStack() as stack:
        files = {
            p: stack.enter_context((output / f"{p}.bin").open("xb")) for p in recorders
        }
        for t, row, score in zip(times, values, scores, strict=True):
            sample = Sample(int(t), tuple(row))
            for policy, recorder in recorders.items():
                packet = recorder.observe(sample, score)
                if packet is not None:
                    files[policy].write(packet.encode())
        for policy, recorder in recorders.items():
            files[policy].write(recorder.finish().encode())
    return tuple(recorders)


def decode(path, times, values, config):
    kept = np.zeros(len(times), dtype=bool)
    with path.open("rb") as stream:
        for packet in read_packets(stream):
            if (packet.channels, packet.budget_bytes, packet.duration_us) != (
                config.channels,
                config.budget_bytes,
                config.epoch_us,
            ):
                raise ValueError("Unexpected packet configuration")
            if not packet.records:
                continue
            stamps = [r.sample.timestamp_us for r in packet.records]
            indices = np.searchsorted(times, stamps)
            if (
                np.any(indices >= len(times))
                or not np.array_equal(times[indices], stamps)
                or not np.array_equal(
                    values[indices], [r.sample.values for r in packet.records]
                )
            ):
                raise ValueError("Packet differs from original observations")
            kept[indices] = True
    return kept


def assess(kept, positives, cases, normal, scorable):
    result = dict(
        samples=int(kept.sum()), scorable_pairs=int(pair_evidence(kept, scorable).sum())
    )
    for name, positive in positives.items():
        evidence = pair_evidence(kept, positive) if name == "ar1" else kept & positive
        result[name] = dict(
            event_positive_samples={
                case.event_id: int(evidence[case.indices].sum()) for case in cases
            },
            hits=[case.event_id for case in cases if evidence[case.indices].any()],
            normal_positive_samples=int((normal & evidence).sum()),
        )
    return result


def run(source, group, output, *, singleton=False):
    output.mkdir(parents=True, exist_ok=False)
    names, times, values, hashes = load_group(source, group)
    rows = selected_annotations(source, names)
    training = partition_rows(rows, 0, TRAIN_END)
    model = fit_native_model(times, values, training, TRAIN_END, output / "scores.npy")
    forecast = fit_forecast(times, values, training, model, output)
    calibrated = training_threshold(times, values, training, model)
    split = np.searchsorted(times, TRAIN_END)
    times, values = times[split:], values[split:]
    config = RecorderConfig(channels=len(names))
    scores = causal_capture_scores(times, values, model.sigma)
    policies = capture(
        times, values, scores, config, output, calibrated, singleton=singleton
    )
    cases, _, normal = build_partition_cases(
        times,
        partition_rows(rows, TRAIN_END, EVAL_END),
        TRAIN_END,
        EVAL_END,
        300_000_000,
    )
    eligible = [case for case in cases if not case.censored and len(case.indices)]
    forecast_scores = forecast.scores(times, values)
    scorable = np.isfinite(forecast_scores)
    positives = dict(
        pca=model.scores(values)[:, 1] > model.thresholds[1],
        ar1=forecast_scores > forecast.threshold,
    )
    results = dict(
        full=assess(
            np.ones(len(times), dtype=bool), positives, eligible, normal, scorable
        )
    )
    for policy in policies:
        path = output / f"{policy}.bin"
        results[policy] = dict(
            assess(
                decode(path, times, values, config),
                positives,
                eligible,
                normal,
                scorable,
            ),
            bytes=path.stat().st_size,
            sha256=sha256(path),
        )
    report = dict(
        group=group,
        channels=names,
        source_sha256=hashes,
        python=platform.python_version(),
        numpy=np.__version__,
        pandas=pd.__version__,
        training_end_us=TRAIN_END,
        evaluation_end_us=EVAL_END,
        config=asdict(config),
        calibrated_threshold=calibrated,
        maximum_difference_score=float(scores.max()),
        calibrated_triggers=int((scores >= calibrated).sum()),
        model=model.to_dict(),
        forecast=forecast.to_dict(),
        normal_samples=int(normal.sum()),
        eligible={c.event_id: len(c.indices) for c in eligible},
        excluded=[c.event_id for c in cases if c.censored or not len(c.indices)],
        results=results,
    )
    (output / "report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n"
    )
    print(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        type=Path,
        default=Path("data/ESA-Mission2"),
        help="Trusted ESA archives only",
    )
    parser.add_argument("--group", type=int, default=27)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    run(args.source, args.group, args.output)
