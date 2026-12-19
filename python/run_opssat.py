"""Frozen OPS-SAT comparison. Verification never scores held-out observations."""

import argparse
import json
from pathlib import Path
import platform
import subprocess
import tempfile
from types import SimpleNamespace

import numpy as np
import pandas as pd

from dataset import sha256
from evaluate_detectors import measure
from qualify_opssat import CUTOFF, audit, fit_channel, read_segments
from retention.forecast import pair_evidence
from retention.native_model import causal_capture_scores
from retention.recorder import RecorderConfig
from run_matched import BUDGETS, benchmark

ROOT = Path(__file__).resolve().parents[1]
LOCK = "protocols/opssat-v1.lock.json"
REF = "refs/heads/study/opssat-v1"
AUDIT = "docs/datasets/opssat-qualification.json"
SEEDS = tuple(range(10))
POLICIES = (
    "reservoir",
    "uniform",
    "threshold",
    "periodic_pairs",
    "swinging_door",
    "linear_error",
    "singleton",
    "paired",
)
PRIMARY = 1024


def write_json(path, data):
    with path.open("x") as stream:
        json.dump(data, stream, indent=2, allow_nan=False)
        stream.write("\n")


def environment():
    return dict(
        python=platform.python_version(),
        implementation=platform.python_implementation(),
        numpy=np.__version__,
        pandas=pd.__version__,
    )


def verify_files(root, lock):
    if environment() != lock["environment"]:
        raise ValueError(
            "Python or dependency versions differ from the frozen environment"
        )
    for name, expected in lock["files"].items():
        if sha256(root / name) != expected:
            raise ValueError(f"Frozen file changed: {name}")


def parameters(df):
    """Bind calibration to training observations before opening the outcome run."""
    models = {}
    for channel in sorted(df.loc[df.us >= CUTOFF, "channel"].unique()):
        train = df[(df.channel == channel) & (df.us < CUTOFF)]
        with tempfile.TemporaryDirectory() as tmp:
            model, trigger = fit_channel(train, Path(tmp))
        models[channel] = dict(forecast=model.to_dict(), trigger=trigger)
    return models


def verify(source):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(ROOT), *args])

    commit = git("rev-parse", "--verify", REF + "^{commit}").decode().strip()
    if git("show", f"{commit}:{LOCK}") != (ROOT / LOCK).read_bytes():
        raise ValueError("Lock differs from the committed snapshot")
    lock = json.loads((ROOT / LOCK).read_text())
    verify_files(ROOT, lock)
    if sha256(source) != lock["source_sha256"]:
        raise ValueError("Source differs from the committed snapshot")
    qualification = json.loads((ROOT / AUDIT).read_text())
    if audit(source) != qualification:
        raise ValueError("Qualification changed")
    if parameters(read_segments(source)) != lock["calibration"]:
        raise ValueError("Training calibration differs from frozen parameters")
    return dict(
        commit=commit,
        lock_sha256=sha256(ROOT / LOCK),
        source_sha256=sha256(source),
        environment=environment(),
    )


def clusters(test):
    """Transitive overlap of closed anomalous intervals across all channels."""
    spans = test[test.anomaly == 1].groupby("segment").us.agg(["min", "max"])
    result = []
    for segment, start, stop in spans.sort_values("min").itertuples():
        if not result or start > result[-1]["end_us"]:
            result.append(dict(start_us=int(start), end_us=int(stop), segments=[]))
        result[-1]["end_us"] = max(result[-1]["end_us"], int(stop))
        result[-1]["segments"].append(str(segment))
    return result


def score_channel(rows, output, budgets=BUDGETS, seeds=SEEDS, expected=None):
    output.mkdir()
    forecast, threshold = fit_channel(rows[rows.us < CUTOFF], output)
    if expected is not None and expected != dict(
        forecast=forecast.to_dict(), trigger=threshold
    ):
        raise ValueError("Calibration changed before scoring")
    test = rows[rows.us >= CUTOFF].reset_index(drop=True)
    if test.empty:
        raise ValueError("Missing evaluation observations")
    times = test.us.to_numpy()
    values = test.value.to_numpy()[:, None]
    if np.any(np.diff(times) <= 0):
        raise ValueError("Nonchronological evaluation stream")
    capture = causal_capture_scores(times, values, forecast.sigma)
    scores = forecast.scores(times, values)
    available = np.isfinite(scores)
    positive = scores > forecast.threshold
    cases = [
        SimpleNamespace(
            event_id=str(seg),
            start_us=int(part.us.iloc[0]),
            indices=part.index.to_numpy(),
        )
        for seg, part in test[test.anomaly == 1].groupby("segment")
    ]
    normal = test.anomaly.to_numpy() == 0
    full = measure(times, cases, normal, available, positive)
    runs = {}
    for cap in budgets:
        config = RecorderConfig(
            channels=1, binary64=True, budget_bytes=cap, threshold=threshold
        )
        for seed in seeds:
            masks, costs = benchmark(
                times, values, capture, config, forecast.sigma, seed
            )
            if set(masks) != set(POLICIES):
                raise ValueError("Incomplete policy comparison")
            results = {}
            for name, kept in masks.items():
                valid = pair_evidence(kept, available)
                result = measure(times, cases, normal, valid, positive)
                result["retention"] = evidence(
                    set(full["first_hit_delay_us"]), set(result["first_hit_delay_us"])
                )
                results[name] = dict(
                    result, samples=int(kept.sum()), pairs=int(valid.sum())
                )
            runs[f"{cap}-{seed}"] = dict(costs=costs, results=results)
    report = dict(
        forecast=forecast.to_dict(),
        trigger=threshold,
        full=full,
        runs=runs,
        normal_samples=int(normal.sum()),
        timestamps=len(times),
    )
    write_json(output / "channel.json", report)
    return report


def evidence(full, hits):
    if not hits <= full:
        raise ValueError("Evidence outside source denominator")
    return dict(
        recoverable=len(full),
        retained=len(hits),
        missed=sorted(full - hits),
        fraction=len(hits) / len(full) if full else None,
    )


def summarize(channels, overlap, budgets=BUDGETS, seeds=SEEDS):
    def union(rows):
        return {k for r in rows for k in r["first_hit_delay_us"]}

    def grouped(ids):
        return {i for i, c in enumerate(overlap) if ids.intersection(c["segments"])}

    full = union([c["full"] for c in channels.values()])
    full_clusters = grouped(full)
    arms = {}
    for cap in budgets:
        for seed in seeds:
            runs = [c["runs"][f"{cap}-{seed}"] for c in channels.values()]
            cost = sum(r["costs"]["bytes_per_policy"] for r in runs)
            for name in POLICIES:
                rows = [r["results"][name] for r in runs]
                hits = union(rows)
                arms[f"{cap}-{seed}-{name}"] = dict(
                    segments=evidence(full, hits),
                    clusters=evidence(full_clusters, grouped(hits)),
                    encoded_bytes=cost,
                    **{
                        key: sum(r[key] for r in rows)
                        for key in (
                            "normal_episodes",
                            "normal_scorable",
                            "normal_positive",
                            "pairs",
                        )
                    },
                )
    contrasts = {}
    for unit in ("segments", "clusters"):
        diffs = []
        for seed in seeds:
            a, b = [
                arms[f"{PRIMARY}-{seed}-{p}"][unit]["fraction"]
                for p in ("paired", "swinging_door")
            ]
            diffs.append(None if a is None else a - b)
        contrasts[unit] = dict(
            paired_minus_swinging_door=diffs,
            mean_difference=None if None in diffs else float(np.mean(diffs)),
        )
    eligible = {k for c in channels.values() for k in c["full"]["event_scorable"]}
    if eligible != {k for c in overlap for k in c["segments"]}:
        raise ValueError("Inconsistent segment population")
    return dict(
        eligible=len(eligible),
        unrecoverable_ids=sorted(eligible - full),
        recoverable_ids=sorted(full),
        primary=contrasts,
        arms=arms,
    )


def evaluate(source, output, provenance, calibration=None):
    output.mkdir(parents=True, exist_ok=False)
    write_json(output / "attempt.json", provenance)
    df = read_segments(source)
    test = df[df.us >= CUTOFF]
    overlap = clusters(test)
    channels = {}
    if calibration is not None and set(test.channel.unique()) != set(calibration):
        raise ValueError("Unexpected evaluation channel set")
    for channel in sorted(test.channel.unique()):
        channels[channel] = score_channel(
            df[df.channel == channel],
            output / channel,
            expected=None if calibration is None else calibration[channel],
        )
        print(f"Finished {channel}", flush=True)
    summary = summarize(channels, overlap)
    write_json(
        output / "report.json",
        dict(
            provenance=provenance,
            clusters=overlap,
            channel_sha256={c: sha256(output / c / "channel.json") for c in channels},
            **summary,
        ),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("verify", "evaluate"))
    parser.add_argument(
        "--source", type=Path, default=ROOT / "data/opssat-ad/segments.csv"
    )
    parser.add_argument("--output", type=Path)
    args = parser.parse_args()
    if args.action == "evaluate" and not args.output:
        parser.error("Evaluation requires a new --output directory")
    provenance = verify(args.source)
    print(json.dumps(provenance, indent=2))
    if args.action == "evaluate":
        evaluate(
            args.source,
            args.output,
            provenance,
            json.loads((ROOT / LOCK).read_text())["calibration"],
        )


if __name__ == "__main__":
    main()
