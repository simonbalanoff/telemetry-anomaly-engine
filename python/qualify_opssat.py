"""Qualify OPS-SAT by timestamp, precision and annotation support. Never score June."""

import argparse
import hashlib
import json
from pathlib import Path
from types import SimpleNamespace
import tempfile

import numpy as np
import pandas as pd

from dataset import sha256
from retention.forecast import fit_forecast
from retention.native_model import causal_capture_scores
from retention.recorder import RecorderConfig
from run_group_pilot import training_threshold
from run_matched import benchmark

DOI = "10.5281/zenodo.15108715"
CSV_SHA256 = "d5201e9e751eb2a53a0ff7c11567dc4239f594ea4b479b2aa66fe67ddcbcb9ba"
PUBLISHED_MD5 = "72f109630abb933a386106897a631188"
CUTOFF = pd.Timestamp("2022-06-01T00:00:00Z").value // 1000
HOUR = 3_600_000_000


def read_segments(path):
    if (
        sha256(path) != CSV_SHA256
        or hashlib.md5(path.read_bytes(), usedforsecurity=False).hexdigest()
        != PUBLISHED_MD5
    ):
        raise ValueError(
            "Expected the original OPS-SAT segments.csv from Zenodo 15108715"
        )
    df = pd.read_csv(path, float_precision="round_trip")
    ns = pd.to_datetime(df.timestamp, utc=True).dt.as_unit("ns").astype("int64")
    if (
        df.isna().any().any()
        or (ns % 1000).any()
        or not np.isfinite(df.value).all()
        or not df.anomaly.isin([0, 1]).all()
    ):
        raise ValueError("Invalid time, value or annotation")
    df["us"] = ns // 1000
    df["evaluation"] = df.us >= CUTOFF
    df = df.sort_values(["channel", "us"])
    segments = df.groupby("segment")
    if (
        df.duplicated(["channel", "us"]).any()
        or (segments[["channel", "anomaly", "evaluation", "train"]].nunique() != 1)
        .any()
        .any()
        or (df.segment != df.segment.shift()).sum() != len(segments)
    ):
        raise ValueError(
            "Duplicate timestamp, overlapping segments or inconsistent split"
        )
    return df


def fit_channel(training, output):
    if training.empty or training.us.max() >= CUTOFF:
        raise ValueError("Expected pre-June training samples only")
    times = training.us.to_numpy()
    values = training.value.to_numpy()[:, None]
    clean = values[training.anomaly.to_numpy() == 0]
    normalizer = SimpleNamespace(
        mean=clean.mean(axis=0),
        sigma=clean.std(axis=0, ddof=1),
        training_end_us=CUTOFF,
        quantile=0.999,
    )
    if (
        len(clean) < 2
        or not np.isfinite(normalizer.sigma).all()
        or normalizer.sigma.min() <= 0
    ):
        raise ValueError("Insufficient nonconstant training data")
    intervals = [
        dict(start_us=int(g.us.min()), end_us=int(g.us.max()) + 1)
        for _, g in training[training.anomaly == 1].groupby("segment")
    ]
    forecast = fit_forecast(times, values, intervals, normalizer, output)
    threshold = training_threshold(times, values, intervals, normalizer)
    return forecast, threshold


def training_fit(training, output):
    forecast, threshold = fit_channel(training, output)
    times = training.us.to_numpy()
    values = training.value.to_numpy()[:, None]
    config = RecorderConfig(channels=1, binary64=True, threshold=threshold)
    _, costs = benchmark(
        times,
        values,
        causal_capture_scores(times, values, forecast.sigma),
        config,
        forecast.sigma,
        0,
    )
    return dict(
        clean_samples=int((training.anomaly == 0).sum()),
        training_pairs=forecast.training_pairs,
        smoke_bytes_per_policy=costs["bytes_per_policy"],
    )


def audit(path):
    df = read_segments(path)
    channels = {}
    for channel, rows in df.groupby("channel"):
        train = rows[~rows.evaluation]
        test = rows[rows.evaluation]
        row = dict(training_samples=len(train), evaluation_samples=len(test))
        channels[channel] = row
        if test.empty:
            row["status"] = "training only"
            continue
        with tempfile.TemporaryDirectory() as tmp:
            row.update(training_fit(train, Path(tmp)))
        stamps = test.us.to_numpy()
        support = np.r_[False, np.diff(stamps) <= 150_000_000]
        row.update(
            status="eligible",
            active_hours=int((test.us // HOUR).nunique()),
            nominal_segments=test[test.anomaly == 0].segment.nunique(),
            anomaly_segments=test[test.anomaly == 1].segment.nunique(),
            anomaly_segments_with_pair=test[
                support & (test.anomaly == 1)
            ].segment.nunique(),
        )
    evaluation = df[df.evaluation]
    intervals = (
        evaluation[evaluation.anomaly == 1]
        .groupby("segment")
        .us.agg(["min", "max"])
        .sort_values("min")
    )
    # Descriptive overlap only. No physical fault IDs are supplied.
    clusters = 0
    end = -1
    for start, stop in intervals.itertuples(index=False, name=None):
        if start > end:
            clusters += 1
        end = max(stop, end)
    return dict(
        doi=DOI,
        segments_sha256=CSV_SHA256,
        cutoff_us=int(CUTOFF),
        published_split_overlaps_in_time=bool(
            df[df.train == 1].us.max() >= df[df.train == 0].us.min()
        ),
        observations=len(df),
        evaluation_samples=len(evaluation),
        evaluation_days=int(evaluation.timestamp.str[:10].nunique()),
        evaluation_anomaly_segments=len(intervals),
        overlap_clusters=clusters,
        evaluation_nominal_segments=evaluation[
            evaluation.anomaly == 0
        ].segment.nunique(),
        channels=channels,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source", type=Path, default=Path("data/opssat-ad/segments.csv")
    )
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    report = audit(args.source)
    with args.output.open("x") as out:
        json.dump(report, out, indent=2, allow_nan=False)
        out.write("\n")
