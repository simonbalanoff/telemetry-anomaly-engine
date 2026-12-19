"""Recompute the exploratory results from per-channel decoded replay records."""

import argparse
import csv
import gzip
import json
from pathlib import Path
from statistics import mean

from report_opssat import RESULTS, CAPS, inspect_run, check

DETECTORS = ("ar1", "level", "shift", "persistent")


def combine(data, archive, clusters):
    rows = []
    timing = []
    ids = [
        k for channel in data.values() for k in channel["full"]["ar1"]["event_scorable"]
    ]
    check(len(ids) == len(set(ids)) == 328, "Segment inventory")
    groups = [set(c["segments"]) for c in clusters]
    for cap in CAPS:
        label = str(cap)
        reports = [r["caps"][label] for r in data.values()]
        exhausted = {k for r in reports for k in r["after"]}
        for seed in range(10):
            frozen = f"{cap}-{seed}"
            arms = [r["runs"][str(seed)] for r in reports]
            for c, arm, r in zip(data, arms, reports, strict=True):
                ref = archive[c]["runs"][frozen]
                check(ref["costs"]["bytes_per_policy"] == r["bytes"], "Unequal costs")
                for policy, h in ref["costs"]["stream_sha256"].items():
                    check(arm[policy]["sha256"] == h, "Changed frozen stream")
                    expected = ref["results"][policy]["first_hit_delay_us"]
                    check(
                        set(arm[policy]["receivers"]["ar1"]["hits"]) == set(expected),
                        "AR hits differ",
                    )
            for name in DETECTORS:
                full = {
                    k
                    for d in data.values()
                    for k in d["full"][name]["first_hit_delay_us"]
                }
                valid_groups = [g for g in groups if g & full]
                for policy in arms[0]:
                    metrics = [a[policy]["receivers"][name] for a in arms]
                    hits = {k for m in metrics for k in m["hits"]}
                    check(hits <= full, "Hit not present in full archive")
                    rows.append(
                        dict(
                            cap=cap,
                            seed=seed,
                            policy=policy,
                            detector=name,
                            encoded_bytes=sum(r["bytes"] for r in reports),
                            recoverable=len(full),
                            retained=len(hits),
                            fraction=len(hits) / len(full) if full else None,
                            recoverable_clusters=len(valid_groups),
                            retained_clusters=sum(bool(g & hits) for g in valid_groups),
                            nominal_pairs_or_windows=sum(
                                m["normal_scorable"] for m in metrics
                            ),
                            nominal_episodes=sum(m["episodes"] for m in metrics),
                            positive_event_samples=sum(
                                m["event_positive"] for m in metrics
                            ),
                        )
                    )
                    if name == "ar1":
                        timing.append(
                            dict(
                                cap=cap,
                                seed=seed,
                                policy=policy,
                                filled_detail_hours=sum(
                                    r["exhausted_hours"] for r in reports
                                ),
                                after=len(exhausted),
                                after_hits=len(hits & exhausted),
                                other=len(full - exhausted),
                                other_hits=len(hits - exhausted),
                            )
                        )
    return rows, timing


def figure(rows, target):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter

    plt.rcParams.update(
        {
            "font.size": 10,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.spines.bottom": False,
            "pdf.fonttype": 42,
            "text.color": "#182e43",
            "axes.labelcolor": "#182e43",
            "xtick.color": "#45566a",
            "ytick.color": "#45566a",
        }
    )
    fig, axes = plt.subplots(2, 2, figsize=(9, 6.1))
    fig.subplots_adjust(
        left=0.08, right=0.98, top=0.82, bottom=0.13, hspace=0.47, wspace=0.2
    )
    series = [
        ("paired", "Original paired", "#596878", "s"),
        ("linear_error", "Local linear error", "#bb541d", "^"),
        ("hybrid", "Replacement with context", "#087565", "o"),
    ]
    names = [
        "Forecast error · 2 samples",
        "Level · 1 sample",
        "Mean shift · 5 samples",
        "Persistent error · 5 samples",
    ]
    for i, (axis, name, receiver) in enumerate(zip(axes.flat, names, DETECTORS)):
        block = [r for r in rows if r["detector"] == receiver]
        axis.set_title(
            name + "   /   n=" + str(block[0]["recoverable"]),
            loc="left",
            fontweight="bold",
            fontsize=11,
            pad=10,
            color="#182e43",
        )
        axis.grid(axis="y", color="#dbe3e6")
        axis.set_axisbelow(True)
        axis.set_ylim(-0.04, 1.05)
        axis.set_yticks([0, 0.25, 0.5, 0.75, 1])
        axis.yaxis.set_major_formatter(PercentFormatter(1, 0))
        axis.set_xticks(range(4), ["256", "512", "1,024", "2,048"])
        axis.tick_params(length=0, pad=5)
        for policy, label, color, marker in series:
            y = [
                mean(
                    r["fraction"]
                    for r in block
                    if r["policy"] == policy and r["cap"] == cap
                )
                for cap in CAPS
            ]
            axis.plot(
                range(4),
                y,
                marker=marker,
                label=label,
                color=color,
                lw=2,
                ms=6,
                markerfacecolor="white" if policy == "hybrid" else color,
                markeredgewidth=1.7,
            )
    fig.legend(
        *axes[0, 0].get_legend_handles_labels(),
        ncol=3,
        frameon=False,
        loc="upper center",
        bbox_to_anchor=(0.5, 1),
    )
    fig.text(
        0.5, 0.035, "Encoded byte cap per active channel-hour", ha="center", fontsize=11
    )
    fig.savefig(target / "detectors.png", dpi=180)
    fig.savefig(target / "detectors.pdf", metadata={"CreationDate": None})
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    args = parser.parse_args()
    report, archive = inspect_run(RESULTS / "opssat-v1")
    data = {}
    for c in archive:
        p = args.path / c / "results.json"
        raw = (
            p.read_bytes()
            if p.is_file()
            else gzip.decompress(p.with_suffix(".json.gz").read_bytes())
        )
        data[c] = json.loads(raw)
    rows, timing = combine(data, archive, report["clusters"])
    target = RESULTS / "replacement"
    target.mkdir(exist_ok=True)
    for c, r in data.items():
        folder = target / c
        folder.mkdir(exist_ok=True)
        path = folder / "results.json.gz"
        if path.exists():
            check(
                json.loads(gzip.decompress(path.read_bytes())) == r,
                "Existing archive differs",
            )
        else:
            path.write_bytes(
                gzip.compress((args.path / c / "results.json").read_bytes(), mtime=0)
            )
    for table, name in [(rows, "arms"), (timing, "timing")]:
        with (target / f"{name}.csv").open("w", newline="") as f:
            w = csv.DictWriter(f, fieldnames=table[0], lineterminator="\n")
            w.writeheader()
            w.writerows(table)
    figure(rows, target)
    print("Verified all frozen packet hashes and segment hits.")
    for cap in CAPS:
        print(cap)
        for policy in dict.fromkeys(r["policy"] for r in rows):
            counts = [
                mean(
                    r["retained"]
                    for r in rows
                    if r["cap"] == cap and r["policy"] == policy and r["detector"] == d
                )
                for d in DETECTORS
            ]
            print(policy, *counts)


if __name__ == "__main__":
    main()
