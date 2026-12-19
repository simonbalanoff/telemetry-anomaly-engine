"""Assess saved pilot streams using source-fixed event and exposure denominators."""

import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path

import numpy as np

from dataset import sha256
from persistent_detector import calibrate, complete_windows, persistent_scores
from prepare_mission2_bundle import TRAIN_END, EVAL_END, selected_annotations
from retention.forecast import ForecastReceiver
from retention.native_model import annotation_mask
from retention.partitioned_events import partition_rows, build_partition_cases
from retention.recorder import RecorderConfig
from run_detector_study import GROUPS
from run_group_pilot import decode, load_group
from run_retention_randomized import load_frozen_model

EPISODE_GAP_US = 300_000_000


def measure(times, cases, normal, available, positive):
    evidence = available & positive
    outside = times[normal & evidence]
    delays = {}
    for case in cases:
        hits = case.indices[evidence[case.indices]]
        if len(hits):
            delays[case.event_id] = int(times[hits[0]] - case.start_us)
    return dict(
        first_hit_delay_us=delays,
        normal_scorable=int((normal & available).sum()),
        normal_positive=len(outside),
        normal_episodes=int(bool(len(outside)))
        + int((np.diff(outside) > EPISODE_GAP_US).sum()),
        event_scorable={c.event_id: int(available[c.indices].sum()) for c in cases},
        event_positive={c.event_id: int(evidence[c.indices].sum()) for c in cases},
    )


def evaluate(source, root, group):
    folder = root / str(group)
    if (folder / "failure.json").exists():
        return json.loads((folder / "failure.json").read_text())
    pilot = json.loads((folder / "report.json").read_text())
    names, times, values, hashes = load_group(source, group)
    if (
        names != pilot["channels"]
        or hashes != pilot["source_sha256"]
        or pilot["group"] != group
    ):
        raise ValueError("Replay inputs changed")
    rows = selected_annotations(source, names)
    model = load_frozen_model(pilot["model"])
    forecast = ForecastReceiver(
        **{
            k: np.array(v) if isinstance(v, list) else v
            for k, v in pilot["forecast"].items()
        }
    )
    split = np.searchsorted(times, TRAIN_END)
    clean = ~annotation_mask(times[:split], partition_rows(rows, 0, TRAIN_END))
    threshold, count = calibrate(forecast, times, values, clean)
    times, values = times[split:], values[split:]
    errors = forecast.scores(times, values)
    signals = {
        "pca": (model.scores(values)[:, 1], model.thresholds[1], 1),
        "ar1": (errors, forecast.threshold, 2),
        "persistent": (persistent_scores(errors), threshold, 5),
    }
    cases, _, normal = build_partition_cases(
        times,
        partition_rows(rows, TRAIN_END, EVAL_END),
        TRAIN_END,
        EVAL_END,
        EPISODE_GAP_US,
    )
    eligible = [c for c in cases if not c.censored and len(c.indices)]
    if {c.event_id: len(c.indices) for c in eligible} != pilot["eligible"]:
        raise ValueError("Event population changed")
    config = RecorderConfig(**pilot["config"])
    policies = {}
    for policy, original in pilot["results"].items():
        if policy == "full":
            kept = np.ones(len(times), dtype=bool)
        else:
            path = folder / f"{policy}.bin"
            if sha256(path) != original["sha256"]:
                raise ValueError("Packet stream hash mismatch")
            kept = decode(path, times, values, config)
        results = {}
        for name, (scores, limit, width) in signals.items():
            valid = complete_windows(kept, width) & np.isfinite(scores)
            result = measure(times, eligible, normal, valid, scores > limit)
            if name in original and (
                original[name]["event_positive_samples"] != result["event_positive"]
                or original[name]["normal_positive_samples"]
                != result["normal_positive"]
            ):
                raise ValueError("Reference receiver results changed")
            results[name] = result
        policies[policy] = dict(
            bytes=original.get("bytes"),
            sha256=original.get("sha256"),
            samples=original["samples"],
            detectors=results,
        )
    print("Evaluated group", group, flush=True)
    return dict(
        channels=names,
        config=pilot["config"],
        environment={key: pilot[key] for key in ("python", "numpy", "pandas")},
        replay_report_sha256=sha256(folder / "report.json"),
        source_sha256=hashes,
        eligible=pilot["eligible"],
        excluded=pilot["excluded"],
        normal_samples=int(normal.sum()),
        training_windows=count,
        calibrated_trigger=pilot["calibrated_threshold"],
        thresholds={k: float(v[1]) for k, v in signals.items()},
        policies=policies,
    )


def summarize(groups):
    valid = [g for g in groups.values() if "error" not in g]
    if not valid:
        raise ValueError("No groups could be evaluated")
    eligible = sorted({event for g in valid for event in g["eligible"]})
    policies = {}
    for policy, arm in valid[0]["policies"].items():
        detectors = {}
        for detector in arm["detectors"]:
            rows = [g["policies"][policy]["detectors"][detector] for g in valid]
            hits = sorted(
                {event for row in rows for event in row["first_hit_delay_us"]}
            )
            detectors[detector] = dict(
                hits=hits,
                **{
                    key: sum(row[key] for row in rows)
                    for key in ("normal_positive", "normal_scorable", "normal_episodes")
                },
            )
        policies[policy] = dict(
            bytes=(
                sum(g["policies"][policy]["bytes"] for g in valid)
                if policy != "full"
                else None
            ),
            detectors=detectors,
        )
    return dict(eligible=eligible, groups_evaluated=len(valid), policies=policies)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/ESA-Mission2"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--workers", type=int, default=2)
    args = parser.parse_args()
    with ProcessPoolExecutor(args.workers) as pool:
        jobs = {g: pool.submit(evaluate, args.source, args.root, g) for g in GROUPS}
        groups = {g: job.result() for g, job in jobs.items()}
    summary = summarize(groups)
    report = dict(
        training_end_us=TRAIN_END,
        evaluation_end_us=EVAL_END,
        episode_gap_us=EPISODE_GAP_US,
        summary=summary,
        remaining_groups=summarize({g: v for g, v in groups.items() if g != 27}),
        protocol_sha256=sha256(Path("protocols/group-detectors.md")),
        implementation_sha256={
            str(p): sha256(p)
            for p in [
                *sorted(Path("python/retention").glob("*.py")),
                *(
                    Path("python") / name
                    for name in (
                        "persistent_detector.py",
                        "run_detector_study.py",
                        "run_group_pilot.py",
                        "evaluate_detectors.py",
                        "prepare_mission2_bundle.py",
                        "audit_mission_channels.py",
                        "run_retention_randomized.py",
                        "dataset.py",
                    )
                ),
            ]
        },
        groups=groups,
    )
    with (args.root / "detectors.json").open("x") as stream:
        json.dump(report, stream, indent=2, allow_nan=False)
        stream.write("\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
