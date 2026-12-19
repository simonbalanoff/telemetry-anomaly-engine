"""Audit annotation coverage and prepare every qualified six-channel pilot group.

This is label-informed input qualification, never detector-based selection. The
original Mission2 experiment and its locked implementation remain unchanged.
"""

import argparse
import csv
import json
from pathlib import Path

import numpy as np
import pandas as pd

from audit_mission_channels import load_trusted_channel
from dataset import atomic_text, sha256
from prepare_mission2_bundle import EVAL_END, TRAIN_END, settings_digest, timestamp_us
from retention.mission import open_bundle
from retention.partitioned_events import CATEGORIES, POLICY, partition_rows

SOURCE_FILES = ("channels.csv", "labels.csv", "anomaly_types.csv")


def read_annotations(source):
    """Validate the full annotation inventory without reading telemetry values."""
    categories = {}
    with (source / "anomaly_types.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            if row["ID"] in categories or row["Category"] not in CATEGORIES:
                raise ValueError("Duplicate event ID or unknown annotation category")
            categories[row["ID"]] = row["Category"]
    rows = []
    seen = set()
    with (source / "labels.csv").open(newline="") as stream:
        for row in csv.DictReader(stream):
            start, end = timestamp_us(row["StartTime"]), timestamp_us(row["EndTime"])
            key = (row["ID"], row["Channel"], start, end)
            if key in seen or start < 0 or end < start:
                raise ValueError("Duplicate or invalid source interval")
            seen.add(key)
            rows.append(
                dict(
                    event_id=row["ID"],
                    source_channel=row["Channel"],
                    category=categories[row["ID"]],
                    start_us=start,
                    end_us=end,
                )
            )
    return rows


def coverage(rows, names):
    """Count distinct IDs; disjoint rows can censor an entire event at a split."""
    events = {}
    for row in rows:
        if row["source_channel"] in names and row["category"] == "Anomaly":
            events.setdefault(row["event_id"], []).append(row)
    contained, crossing, training = [], [], []
    for event_id, annotations in sorted(events.items()):
        intersects = any(
            (
                TRAIN_END <= r["start_us"] < EVAL_END
                if r["start_us"] == r["end_us"]
                else r["start_us"] < EVAL_END and r["end_us"] > TRAIN_END
            )
            for r in annotations
        )
        if intersects:
            inside = all(
                TRAIN_END <= r["start_us"] < EVAL_END and r["end_us"] <= EVAL_END
                for r in annotations
            )
            (contained if inside else crossing).append(event_id)
        if any(r["start_us"] < TRAIN_END for r in annotations):
            training.append(event_id)
    return dict(
        all_anomaly_ids=sorted(events),
        training_intersecting_ids=training,
        evaluation_contained_ids=contained,
        evaluation_boundary_ids=crossing,
    )


def inventory(source):
    metadata = pd.read_csv(source / "channels.csv")
    if metadata.Channel.duplicated().any():
        raise ValueError("Duplicate metadata channels")
    rows = read_annotations(source)
    if set(r["source_channel"] for r in rows) - set(metadata.Channel):
        raise ValueError("Annotations reference unknown channels")
    groups = []
    for group, members in metadata.groupby("Group", sort=True):
        names = sorted(members.Channel, key=lambda name: int(name.rsplit("_", 1)[1]))
        numeric_target = bool(
            members.Target.eq("YES").all() and members.Categorical.eq("NO").all()
        )
        counts = coverage(rows, names)
        groups.append(
            dict(
                group=int(group),
                channels=names,
                numeric_target=numeric_target,
                six_channel_interface=len(names) == 6,
                qualified_pilot_candidate=bool(
                    numeric_target
                    and len(names) == 6
                    and counts["evaluation_contained_ids"]
                ),
                **counts,
            )
        )
    return dict(
        format="TAE-ANNOTATION-COVERAGE",
        version=1,
        source_sha256={name: sha256(source / name) for name in SOURCE_FILES},
        auditor_sha256=sha256(Path(__file__)),
        training_end_us=TRAIN_END,
        evaluation_end_us=EVAL_END,
        groups=groups,
        channels={name: coverage(rows, [name]) for name in metadata.Channel},
        interpretation="Label-informed annotation inventory, not measured detector performance or sample-level eligibility. Shared event IDs are not independent faults.",
    )


def prepare_group(source, report, group, protocol, output):
    """Preserve native values and original annotations; reject any incompatibility."""
    candidate = next(row for row in report["groups"] if row["group"] == group)
    if not candidate["qualified_pilot_candidate"]:
        raise ValueError("Group does not satisfy the declared pilot inclusion rule")
    if report["source_sha256"] != {
        name: sha256(source / name) for name in SOURCE_FILES
    }:
        raise ValueError("Source annotations/metadata changed after coverage audit")
    output.mkdir(parents=True, exist_ok=True)
    if any(output.iterdir()):
        raise ValueError("Preserve completed bundles; use an empty directory")
    names = candidate["channels"]
    reference = values = None
    archive_hashes = {}
    for column, name in enumerate(names):
        path = source / "channels" / f"{name}.zip"
        archive_hashes[name] = sha256(path)
        series = load_trusted_channel(path, name)
        if not isinstance(series.index, pd.DatetimeIndex):
            raise ValueError("Native timestamps must use a DatetimeIndex")
        times = series.index.as_unit("ns").asi8
        if (
            not len(times)
            or np.any(times < 0)
            or np.any(times % 1000)
            or np.any(np.diff(times) <= 0)
        ):
            raise ValueError(
                "Native timestamps must increase at exact microsecond precision"
            )
        times = times // 1000
        if reference is None:
            reference = times.copy()
            if not np.any(times < TRAIN_END) or not np.any(
                (times >= TRAIN_END) & (times < EVAL_END)
            ):
                raise ValueError("Training and evaluation both need observations")
            if times[-1] >= EVAL_END:
                raise ValueError("Source extends beyond declared evaluation endpoint")
            np.save(output / "timestamps.npy", reference.astype("<i8"))
            values = np.lib.format.open_memmap(
                output / "values.npy", mode="w+", dtype="<f4", shape=(len(times), 6)
            )
        elif not np.array_equal(reference, times):
            raise ValueError(
                "Native channels are asynchronous; no filling or intersection allowed"
            )
        for first in range(0, len(times), 262144):
            chunk = series.iloc[first : first + 262144].to_numpy()
            if not np.issubdtype(chunk.dtype, np.number) or np.iscomplexobj(chunk):
                raise ValueError("Native measurements must be real numeric values")
            with np.errstate(over="ignore", invalid="ignore"):
                encoded = chunk.astype("<f4")
            if not np.isfinite(encoded).all() or not np.array_equal(
                chunk, encoded.astype(chunk.dtype)
            ):
                raise ValueError("Native measurements must be lossless finite binary32")
            values[first : first + len(chunk), column] = encoded
        print(
            f"Verified group {group}, {name}: {len(times):,} native observations",
            flush=True,
        )
    values.flush()
    annotations = [
        dict(r, channel=41 + names.index(r["source_channel"]))
        for r in read_annotations(source)
        if r["source_channel"] in names
    ]
    for filename, start, end in (
        ("training_events.json", 0, TRAIN_END),
        ("evaluation_events.json", TRAIN_END, EVAL_END),
    ):
        atomic_text(
            output / filename,
            json.dumps(partition_rows(annotations, start, end), indent=2) + "\n",
        )
    settings = json.loads(Path("protocols/cross-mission-v1.json").read_text())
    manifest = dict(
        format="TAE-MISSION",
        version=1,
        mission="ESA-Mission2",
        group=group,
        channels=names,
        observation_semantics="synchronized-native-no-fill",
        annotation_policy=POLICY,
        training_end_us=TRAIN_END,
        evaluation_start_us=TRAIN_END,
        evaluation_end_us=EVAL_END,
        study_protocol_sha256=sha256(protocol),
        retention_settings_digest=settings_digest(settings),
        preparer_sha256=sha256(Path(__file__)),
        coverage_audit=report,
        source_archive_sha256=archive_hashes,
        files={
            name: sha256(output / name)
            for name in (
                "timestamps.npy",
                "values.npy",
                "training_events.json",
                "evaluation_events.json",
            )
        },
    )
    atomic_text(output / "manifest.json", json.dumps(manifest, indent=2) + "\n")
    open_bundle(output)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=Path("data/ESA-Mission2"))
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--prepare-all", action="store_true")
    parser.add_argument(
        "--protocol",
        type=Path,
        default=Path("protocols/mission2-coverage-followup-v2.md"),
    )
    parser.add_argument(
        "--bundle-root", type=Path, default=Path("data/mission2-qualified-v2")
    )
    args = parser.parse_args()
    if args.report.exists():
        raise ValueError("Preserve completed audits; choose a new report path")
    report = inventory(args.source)
    atomic_text(args.report, json.dumps(report, indent=2) + "\n")
    candidates = [r for r in report["groups"] if r["qualified_pilot_candidate"]]
    print(json.dumps(candidates, indent=2), flush=True)
    if args.prepare_all:
        for row in candidates:
            bundle = args.bundle_root / f"group-{row['group']}"
            manifest = prepare_group(
                args.source, report, row["group"], args.protocol, bundle
            )
            atomic_text(
                args.report.parent / f"mission2-group-{row['group']}-manifest-v2.json",
                json.dumps(manifest, indent=2) + "\n",
            )


if __name__ == "__main__":
    main()
