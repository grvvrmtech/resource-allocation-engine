"""Charts for the docs, drawn from results/*.csv."""
import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
INK, SOFT, GRID = "#191919", "#666666", "#e4e4e4"
COLOUR = {"greedy": "#257de0", "hungarian": "#f47230", "lns": "#00b894", "exact": "#191919"}
MARK = {"greedy": "o", "hungarian": "s", "lns": "D", "exact": "^"}
NAME = {"greedy": "Greedy", "hungarian": "Hungarian rounds", "lns": "Neighbourhood search", "exact": "Exact"}
plt.rcParams.update({"font.size": 10, "axes.edgecolor": GRID, "text.color": INK, "axes.labelcolor": SOFT,
                     "xtick.color": SOFT, "ytick.color": INK, "axes.spines.top": False, "axes.spines.right": False,
                     "figure.dpi": 170})


def rows(name):
    with open(ROOT / "results" / f"{name}.csv") as f:
        return list(csv.DictReader(f))


def gaps():
    data = rows("benchmark_summary")
    scenarios = [("normal", "Normal day"), ("few_trucks", "Short of trucks"), ("cold_rush", "Cold chain rush"),
                 ("tight_windows", "Tight windows"), ("single_drop", "One drop per truck")]
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    for y, (key, _) in enumerate(scenarios):
        ax.axhline(y, color=GRID, lw=1, zorder=0)
        for s, dy in (("greedy", 0.16), ("hungarian", 0.0), ("lns", -0.16)):
            r = next(r for r in data if r["scenario"] == key and r["strategy"] == s)
            ax.plot(float(r["gap_pct"]), y + dy, MARK[s], color=COLOUR[s], ms=8, mec="white", mew=1,
                    label=NAME[s] if y == 0 else None, clip_on=False)
    ax.set_yticks(range(len(scenarios)), [n for _, n in scenarios])
    ax.invert_yaxis()
    ax.set_xlim(0, 32)
    ax.set_xlabel("Average cost above the proven lower bound (%)")
    ax.tick_params(length=0, axis="x")
    ax.tick_params(length=0, axis="y", pad=12)
    ax.spines["left"].set_visible(False)
    ax.legend(frameon=False, ncol=3, loc="upper center", bbox_to_anchor=(0.42, 1.17), handletextpad=0.2)
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "gaps.png")


def scaling():
    data = rows("scaling")
    fig, ax = plt.subplots(figsize=(6.6, 2.9))
    for s in ("greedy", "lns", "exact"):
        pts = sorted((int(r["orders"]), max(float(r["runtime_s"]), 0.001), r["status"]) for r in data if r["strategy"] == s)
        ax.scatter([p[0] for p in pts], [p[1] for p in pts], s=42, marker=MARK[s], edgecolors=COLOUR[s], linewidths=1.3,
                   facecolors=[COLOUR[s] if s != "exact" or p[2] == "optimal" else "white" for p in pts], label=NAME[s])
    ax.set_yscale("log")
    ax.set_xlabel("Orders in the day (synthetic, tight windows)")
    ax.set_ylabel("Seconds")
    ax.grid(axis="y", color=GRID, lw=0.7)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)
    handles, labels = ax.get_legend_handles_labels()
    handles.append(plt.Line2D([], [], marker="^", ls="", mfc="white", mec=INK, ms=6))
    ax.legend(handles, [*labels, "Exact, stopped before proof"], frameon=False, ncol=4, loc="upper center",
              bbox_to_anchor=(0.47, 1.18), handletextpad=0.1, columnspacing=1.2, fontsize=9)
    fig.tight_layout()
    fig.savefig(ROOT / "docs" / "scaling.png")


if __name__ == "__main__":
    gaps()
    if (ROOT / "results" / "scaling.csv").exists():
        scaling()
