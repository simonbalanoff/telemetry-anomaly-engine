"""Draw post-study diagnostics and verify the arithmetic from archived outputs."""

from pathlib import Path
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import numpy as np

out = Path(__file__).resolve().parents[1] / "docs/results/followup"
a = pd.read_csv(out / "alarms.csv.gz")
assert ((a.full - a.lost + a.extra) == a.retained).all()
s = pd.read_csv(out / "stress.csv.gz")
t = pd.read_csv(out / "ties.csv")
q = s.query("scenario=='base'").merge(t)
q = q[q.group.isin(["ceiling", "floor", "partial"])]
assert q[q.kept_endpoints != q.shared_endpoints].channel.nunique() == 28
assert q.same_hits.all()
ink, green, red = "#152e46", "#00766d", "#b34421"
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
        out / (name + ".pdf"), bbox_inches="tight", metadata={"CreationDate": None}
    )
    fig.savefig(out / (name + ".png"), dpi=170, bbox_inches="tight")
    plt.close(fig)


fig, (ax, bx) = plt.subplots(1, 2, figsize=(9.2, 2.9), gridspec_kw={"wspace": 0.52})
groups = ["ceiling", "partial", "floor"]
y = np.arange(3)
n = t.group.value_counts().loc[groups]
ax.barh(y, n, color=[green, "#7593a8", red], height=0.54)
for i, count in enumerate(n):
    ax.text(count + 0.8, i, str(count), va="center", weight="bold")
ax.set(
    yticks=y,
    yticklabels=["All hits", "Some hits", "No hits"],
    xlim=(0, 43),
    xticks=[0, 10, 20, 30, 40],
    xlabel="Tied channels",
)
ax.invert_yaxis()
ax.set_title("A    What the 46 ties mean", loc="left", weight="bold", color=ink)
data = (
    a.query("policy=='hybrid' and detector=='ar1'")
    .groupby(["seed", "gap"])
    .sum(numeric_only=True)
    .groupby("gap")
    .mean()
)
for label, col, color, offset in [
    ("Full stream", "full", ink, -0.18),
    ("Hybrid", "retained", green, 0.18),
]:
    bars = bx.bar(y + offset, data[col], color=color, width=0.34, label=label)
    bx.bar_label(bars, fontsize=9, padding=2)
bx.set(
    xticks=y,
    xticklabels=["5", "25", "75"],
    xlabel="Gap for splitting episodes (indices)",
    ylim=(0, 705),
    yticks=[0, 200, 400, 600],
)
bx.legend(frameon=False, loc="upper right", fontsize=9)
bx.set_title("B    Off-label forecast episodes", loc="left", weight="bold", color=ink)
for axis in (ax, bx):
    axis.tick_params(length=0)
save(fig, "diagnostics")
fig, ax = plt.subplots(figsize=(8.8, 2.8))
perf = pd.read_csv(out / "performance.csv")
for name, label, color, marker in [
    ("ReplacementRecorder", "Original", ink, "o"),
    ("FastRecorder", "Optimized", green, "s"),
]:
    p = perf[perf.policy == name]
    ax.loglog(p.slots, p.close_ms, color=color, marker=marker, label=label, lw=2)
ax.set(
    xticks=p.slots,
    xticklabels=p.slots,
    xlabel="Raw sample slots",
    ylabel="Median close time (ms)",
)
ax.minorticks_off()
ax.grid(axis="y", color="#dce5e9")
ax.legend(frameon=False)
save(fig, "timing")
