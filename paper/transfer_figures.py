"""Recreate transfer figures, checking channel effects against the archived table."""

from pathlib import Path
import gzip
import json
import numpy as np
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

root = Path(__file__).resolve().parents[1] / "docs/results/transfer"
paired = pd.read_csv(root / "paired.csv")
d = paired.query("mission=='pooled'")
records = json.load(gzip.open(root / "validation.json.gz"))
values = {}
for rec in records:
    row = []
    for name in ["hybrid", "snapshots"]:
        scores = []
        for detector, full in rec["full"].items():
            if full["hits"]:
                runs = [
                    len(r["scores"][detector]["hits"])
                    for r in rec["runs"]
                    if r["cap"] == 1024 and r["policy"] == name
                ]
                assert len(runs) == 3
                scores.append(sum(runs) / (3 * len(full["hits"])))
        if scores:
            row.append(np.mean(scores))
    if row:
        values[rec["channel"]] = row
primary = d.query("cap==1024 and comparator=='snapshots'").iloc[0]
assert np.allclose(
    np.mean(list(values.values()), axis=0), [primary.hybrid, primary.baseline]
)
diff = {k: 100 * (a - b) for k, (a, b) in values.items() if not np.isclose(a, b)}
assert len(diff) == primary.wins + primary.losses
ink, teal, orange = "#152e46", "#00766d", "#b34421"
plt.rcParams.update(
    {
        "text.color": ink,
        "axes.labelcolor": ink,
        "xtick.color": ink,
        "ytick.color": ink,
        "font.size": 10,
        "axes.spines.top": False,
        "axes.spines.right": False,
        "axes.spines.left": False,
        "axes.spines.bottom": False,
    }
)


def save(fig, name):
    fig.savefig(
        root / (name + ".pdf"), bbox_inches="tight", metadata={"CreationDate": None}
    )
    fig.savefig(root / (name + ".png"), dpi=180, bbox_inches="tight")
    plt.close(fig)


fig, axes = plt.subplots(1, 3, figsize=(9, 3.45), sharey=True)
labels = [
    "Hybrid",
    "Snapshots",
    "Blocks",
    "Linear",
    "SQUISH",
    "Delta",
    "Reservoir",
    "Uniform",
]
for ax, cap in zip(axes, [256, 512, 1024]):
    sub = d[d.cap == cap].set_index("comparator")
    scores = [sub.hybrid.iloc[0]] + [
        sub.at[k, "baseline"]
        for k in [
            "snapshots",
            "blocks",
            "linear",
            "squish",
            "delta",
            "reservoir",
            "uniform",
        ]
    ]
    ax.set(
        xlim=(0, 100),
        xticks=[0, 50, 100],
        xticklabels=["0", "50", "100%"],
        yticks=range(8),
        yticklabels=labels,
    )
    ax.set_title(f"{cap:,} bytes", fontweight="bold", color=ink)
    ax.set_axisbelow(True)
    ax.grid(axis="x", color="#dce5e9")
    ax.tick_params(length=0)
    ax.barh(
        range(8),
        np.array(scores) * 100,
        color=[teal, ink] + ["#98afc1"] * 6,
        height=0.61,
    )
    for i, m in enumerate(scores):
        ax.text(100 * m + 1.6, i, f"{m*100:.1f}", va="center", fontsize=9)
axes[0].invert_yaxis()
save(fig, "budgets")
fig, ax = plt.subplots(figsize=(8.8, 2.65))
order = sorted(diff, key=diff.get)
ax.axvline(0, color=ink, lw=0.8)
for i, k in enumerate(order):
    x = diff[k]
    color = teal if x > 0 else orange
    ax.plot([0, x], [i, i], lw=2, color=color)
    ax.scatter(x, i, s=35, color=color, zorder=3)
    ax.text(
        x + np.sign(x) * 3,
        i,
        f"{x:+.1f}",
        ha="left" if x > 0 else "right",
        va="center",
        fontsize=9,
    )
ax.set(
    xlim=(-125, 125),
    yticks=range(len(order)),
    yticklabels=order,
    xticks=[-100, -50, 0, 50, 100],
    xlabel="Hybrid minus snapshots (percentage points)",
)
ax.tick_params(length=0)
ax.text(-108, 7, "46 additional channels tied", weight="bold", color=ink)
save(fig, "effects")
