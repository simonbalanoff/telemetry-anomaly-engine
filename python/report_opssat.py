"""Verify the frozen OPS-SAT outputs and regenerate tables and descriptive figures."""

import argparse
import csv
import gzip
import hashlib
import json
from pathlib import Path
from statistics import mean, median

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "docs/results"
PAPER = ROOT / "paper/generated"
CAPS = [256, 512, 1024, 2048]
NAMES = {
    "paired": "Adaptive paired",
    "swinging_door": "Swinging door",
    "singleton": "Adaptive singleton",
    "threshold": "Threshold",
    "linear_error": "Local linear error",
    "periodic_pairs": "Periodic pairs",
    "uniform": "Uniform",
    "reservoir": "Reservoir",
}
A, B = "paired", "swinging_door"


def check(ok, message):
    if not ok:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def save_csv(name, rows):
    with (RESULTS / name).open("w", newline="") as out:
        writer = csv.DictWriter(out, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def read_report(path):
    if path.is_file():
        return path.read_bytes()
    return gzip.decompress(path.with_suffix(".json.gz").read_bytes())


def inspect_run(path):
    raw = read_report(path / "report.json")
    report = json.loads(raw)
    lock = (ROOT / "protocols/opssat-v1.lock.json").read_bytes()
    provenance = report["provenance"]
    check(
        provenance == json.loads(read_report(path / "attempt.json")),
        "Attempt mismatch",
    )
    check(provenance["lock_sha256"] == digest(lock), "Lock mismatch")
    settings = json.loads(lock)
    check(
        settings["source_sha256"] == provenance["source_sha256"]
        and settings["environment"] == provenance["environment"],
        "Provenance mismatch",
    )
    check(set(report["channel_sha256"]) == set(settings["calibration"]), "Channel set")
    channels = {}
    for ch, h in report["channel_sha256"].items():
        data = read_report(path / ch / "channel.json")
        check(h == digest(data), "Channel hash")
        c = channels[ch] = json.loads(data)
        check(
            settings["calibration"][ch]
            == dict(trigger=c["trigger"], forecast=c["forecast"]),
            "Calibration mismatch",
        )
        check(len(c["runs"]) == 40, "Incomplete comparison")
    return report, channels


def analyze(report, channels):
    population = [k for c in channels.values() for k in c["full"]["event_scorable"]]
    eligible = set(population)
    full = {k for c in channels.values() for k in c["full"]["first_hit_delay_us"]}
    clusters = [set(row["segments"]) for row in report["clusters"]]
    check(
        len(population) == len(eligible) == report["eligible"] == 328,
        "Segment inventory",
    )
    check(
        len(clusters) == 36
        and set.union(*clusters) == eligible
        and sum(map(len, clusters)) == 328,
        "Clusters",
    )
    check(
        set(report["recoverable_ids"]) == full
        and set(report["unrecoverable_ids"]) == eligible - full,
        "Recoverable IDs",
    )
    active = [c for c in clusters if c & full]
    check(full and len(report["arms"]) == 320, "Undefined denominator or missing arms")
    rows, primary, per_channel = [], [], []
    for cap in CAPS:
        for seed in range(10):
            runs = {k: c["runs"][f"{cap}-{seed}"] for k, c in channels.items()}
            for run in runs.values():
                check(
                    set(run["results"])
                    == set(run["costs"]["stream_sha256"])
                    == set(NAMES),
                    "Policy set",
                )
                check(run["costs"]["peak_bytes"] <= cap, "Cap exceeded")
            hits = {}
            for name in NAMES:
                key = f"{cap}-{seed}-{name}"
                arm = report["arms"][key]
                results = [run["results"][name] for run in runs.values()]
                for run, r in zip(runs.values(), results):
                    cost = run["costs"]
                    check(
                        cost["bytes_per_policy"]
                        == 34 * cost["active_hours"] + 20 * r["samples"],
                        "Cost mismatch",
                    )
                    check(
                        {k for k, v in r["event_positive"].items() if v}
                        == set(r["first_hit_delay_us"]),
                        "Event mismatch",
                    )
                seen = hits[name] = {
                    k for r in results for k in r["first_hit_delay_us"]
                }
                count = sum(bool(c & seen) for c in active)
                check(
                    seen <= full and arm["segments"]["missed"] == sorted(full - seen),
                    "Inconsistent retained set",
                )
                check(
                    len(seen) / len(full) == arm["segments"]["fraction"]
                    and count / len(active) == arm["clusters"]["fraction"],
                    "Ratio mismatch",
                )
                check(
                    arm["encoded_bytes"]
                    == sum(r["costs"]["bytes_per_policy"] for r in runs.values()),
                    "Total bytes",
                )
                stats = {
                    k: sum(r[k] for r in results)
                    for k in (
                        "pairs",
                        "normal_scorable",
                        "normal_positive",
                        "normal_episodes",
                    )
                }
                check(all(arm[k] == v for k, v in stats.items()), "Exposure mismatch")
                delays = [
                    x / 1e6 for r in results for x in r["first_hit_delay_us"].values()
                ]
                rows.append(
                    dict(
                        cap=cap,
                        seed=seed,
                        policy=name,
                        encoded_bytes=arm["encoded_bytes"],
                        recoverable=len(full),
                        retained=len(seen),
                        fraction=len(seen) / len(full),
                        clusters_recoverable=len(active),
                        clusters_retained=count,
                        median_first_hit_seconds=median(delays) if delays else None,
                        **stats,
                    )
                )
            if cap == 1024:
                a, b = hits[A], hits[B]
                diff = len(a) / len(full) - len(b) / len(full)
                delta = (
                    sum(bool(c & a) for c in active) - sum(bool(c & b) for c in active)
                ) / len(active)
                for unit, value in [("segments", diff), ("clusters", delta)]:
                    check(
                        abs(
                            value
                            - report["primary"][unit]["paired_minus_swinging_door"][
                                seed
                            ]
                        )
                        < 1e-12,
                        "Seed contrast",
                    )
                primary.append(
                    dict(
                        seed=seed,
                        paired=len(a),
                        swinging_door=len(b),
                        both=len(a & b),
                        paired_only=len(a - b),
                        door_only=len(b - a),
                        neither=len(full - a - b),
                        difference_pp=100 * diff,
                        cluster_difference_pp=100 * delta,
                    )
                )
                for ch, c in channels.items():
                    ids = set(c["full"]["first_hit_delay_us"])
                    per_channel.append(
                        dict(
                            channel=ch,
                            seed=seed,
                            eligible=len(c["full"]["event_scorable"]),
                            recoverable=len(ids),
                            paired=len(a & ids),
                            swinging_door=len(b & ids),
                        )
                    )
    for unit, col in [
        ("segments", "difference_pp"),
        ("clusters", "cluster_difference_pp"),
    ]:
        check(
            abs(
                mean(x[col] for x in primary) / 100
                - report["primary"][unit]["mean_difference"]
            )
            < 1e-12,
            "Primary estimate",
        )
    return rows, primary, per_channel


def diagnostics(report, channels, source):
    """Post-hoc timing and leave-one-cluster-out checks. No receiver refitting."""
    check(
        digest(source.read_bytes()) == report["provenance"]["source_sha256"],
        "Source mismatch",
    )
    import pandas as pd

    df = pd.read_csv(source, usecols=["segment", "timestamp"])
    onset = (
        pd.to_datetime(df.timestamp, utc=True)
        .dt.as_unit("us")
        .astype("int64")
        .groupby(df.segment.astype(str))
        .min()
    )
    endpoints = {
        k: int(onset[k]) + d
        for ch in channels.values()
        for k, d in ch["full"]["first_hit_delay_us"].items()
    }
    full = set(endpoints)
    ids = {}
    for policy in [A, B, "linear_error", "singleton"]:
        sets = [
            {
                k
                for c in channels.values()
                for k in c["runs"][f"1024-{seed}"]["results"][policy][
                    "first_hit_delay_us"
                ]
            }
            for seed in range(10)
        ]
        check(
            all(s == sets[0] for s in sets), "Diagnostic requires stable hit identities"
        )
        ids[policy] = sets[0]
    differences = []
    for cluster in report["clusters"]:
        keep = full - set(cluster["segments"])
        differences.append(100 * (len(ids[A] & keep) - len(ids[B] & keep)) / len(keep))
    timing = []
    for i in range(4):
        unit = {k for k, t in endpoints.items() if t % 3600000000 // 900000000 == i}
        timing.append(
            dict(
                minute_start=i * 15,
                recoverable=len(unit),
                **{k: len(v & unit) for k, v in ids.items()},
            )
        )
    return dict(
        time_bins=timing,
        leave_one_cluster_out_pp=differences,
        same_adaptive_segments=ids[A] == ids["singleton"],
        additional_linear_segments=len(ids["linear_error"] - ids[A]),
        paired_only_vs_linear=len(ids[A] - ids["linear_error"]),
    )


def artifacts(rows, diag):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.ticker import PercentFormatter
    import pandas as pd

    data = pd.DataFrame(rows)
    table = data[data.cap == 1024].groupby("policy")
    lines = [
        r"\begin{tabular}{lrrrrr}",
        r"\toprule",
        r"Policy & Hits & Seed range & Clusters & Nominal pairs & Episodes \\",
        r"\midrule",
    ]
    for name in table.retained.mean().sort_values(ascending=False).index:
        block = table.get_group(name)
        hits = block.retained
        lines.append(
            f"{NAMES[name]} & {hits.mean():.1f} & {hits.min()}--{hits.max()} & {block.clusters_retained.mean():.1f} & {block.normal_scorable.mean():,.1f} & {block.normal_episodes.mean():.1f} "
            + r"\\"
        )
    lines.extend([r"\bottomrule", r"\end{tabular}"])
    (PAPER / "opssat_results.tex").write_text("\n".join(lines) + "\n")
    plt.rcParams.update(
        {
            "font.size": 9,
            "axes.spines.top": False,
            "axes.spines.right": False,
            "axes.spines.left": False,
            "axes.spines.bottom": False,
            "pdf.fonttype": 42,
            "svg.fonttype": "none",
            "svg.hashsalt": "opssat",
            "text.color": "#182e43",
            "axes.labelcolor": "#182e43",
            "xtick.color": "#45566a",
            "ytick.color": "#45566a",
        }
    )
    fig, axes = plt.subplots(1, 2, figsize=(8.7, 3.5))
    fig.subplots_adjust(left=0.068, bottom=0.23, right=0.985, top=0.76, wspace=0.24)
    series = [
        ("linear_error", "#137763", "o"),
        (A, "#2856a0", "s"),
        (B, "#b04b1b", "^"),
    ]
    for j, (ax, title) in enumerate(
        zip(axes, ["A   Retention by encoded cost", "B   Timing within the hour"])
    ):
        ax.set_title(
            title, loc="left", fontsize=11, fontweight="bold", color="#182e43", pad=12
        )
        ax.set_axisbelow(True)
        ax.grid(axis="y", color="#dae1e7", linewidth=0.7)
        ax.set_ylim(0, 1.045)
        ax.set_yticks([0, 0.25, 0.5, 0.75, 1])
        ax.yaxis.set_major_formatter(PercentFormatter(1, 0))
        ax.tick_params(length=0, pad=5)
        for name, color, marker in series:
            if j == 0:
                d = data[data.policy == name].groupby("encoded_bytes").fraction.mean()
                ax.plot(
                    d.index / 1000,
                    d.values,
                    label=NAMES[name],
                    marker=marker,
                    lw=2,
                    ms=5,
                    color=color,
                    clip_on=False,
                )
            else:
                x = range(4)
                bins = diag["time_bins"]
                ax.plot(
                    x,
                    [b[name] / b["recoverable"] for b in bins],
                    marker=marker,
                    lw=2,
                    ms=5,
                    color=color,
                )
        if j == 0:
            ax.set_xticks(
                [27.178, 52.858, 108.498, 217.638], ["27.2", "52.9", "108.5", "217.6"]
            )
            ax.set_xlabel("Total encoded kB per policy", labelpad=9)
        else:
            ax.set_xticks(
                range(4),
                [
                    f"{i*15}–{i*15+14}\n(n={b['recoverable']})"
                    for i, b in enumerate(bins)
                ],
            )
            ax.set_xlabel("Minute of first full-archive hit (UTC)", labelpad=7)
    fig.legend(loc="upper center", ncol=3, frameon=False, bbox_to_anchor=(0.5, 1.01))
    fig.savefig(PAPER / "opssat.pdf", metadata={"CreationDate": None})
    fig.savefig(RESULTS / "opssat.svg", metadata={"Date": None})
    fig.savefig(RESULTS / "opssat.png", dpi=190)
    svg = RESULTS / "opssat.svg"
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text().splitlines()))
    plt.close(fig)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    parser.add_argument(
        "--source", type=Path, default=ROOT / "data/opssat-ad/segments.csv"
    )
    args = parser.parse_args()
    report, channels = inspect_run(args.path)
    rows, primary, per_channel = analyze(report, channels)
    diag = diagnostics(report, channels, args.source)
    (RESULTS / "opssat-diagnostics.json").write_text(json.dumps(diag, indent=2) + "\n")
    artifacts(rows, diag)
    save_csv("opssat-arms.csv", rows)
    save_csv("opssat-primary.csv", primary)
    save_csv("opssat-channels.csv", per_channel)
    archive = RESULTS / "opssat-v1"
    archive.mkdir(exist_ok=True)
    for name in [
        "attempt.json",
        "report.json",
        *(f"{c}/channel.json" for c in channels),
    ]:
        target = archive / (name + ".gz")
        target.parent.mkdir(exist_ok=True)
        data = read_report(args.path / name)
        if target.exists():
            check(
                gzip.decompress(target.read_bytes()) == data,
                "Refusing to replace original outcome",
            )
        else:
            target.write_bytes(gzip.compress(data, mtime=0))
    print("Verified all channel reports, costs, hits and primary differences.")


if __name__ == "__main__":
    main()
