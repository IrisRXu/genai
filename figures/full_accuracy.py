"""Run with Python, seaborn 0.13, matplotlib and pandas."""
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import PercentFormatter
import pandas as pd
import seaborn as sns

out = Path(__file__).resolve().parent

def plot(rows):
    runs = [r["condition"].split("+")[0] for r in rows]
    data = pd.DataFrame({"Run": runs, "Easy": [float(r["easy_percent"]) for r in rows],
                         "Hard": [float(r["hard_percent"]) for r in rows]})
    sns.set_theme(style="whitegrid", context="paper", font_scale=1.35,
                  rc={"pdf.fonttype":42, "svg.fonttype":"none", "svg.hashsalt":"dabstep"})
    fig, ax = plt.subplots(figsize=(7.2,4.25), layout="constrained")
    sns.barplot(data=data.melt("Run",var_name="Difficulty",value_name="Accuracy"),
                x="Run", y="Accuracy", hue="Difficulty", palette=["#296494","#CE642A"],
                errorbar=None, saturation=1, gap=.08, width=.74, ax=ax)
    for bars in ax.containers:
        ax.bar_label(bars, fmt="%.2f%%", padding=3, fontsize=10, color="#172F45")
    ax.set(ylim=(0,100), xlabel="Run ID", ylabel="Accuracy")
    ax.yaxis.set_major_formatter(PercentFormatter(100))
    ax.grid(axis="y", color="#DFE6EB", linewidth=.7)
    ax.legend(loc="lower center",bbox_to_anchor=(.5,1),ncol=2,frameon=False)
    sns.despine(left=True)
    for ext in ("pdf","png","svg"):
        fig.savefig(out / f"full_accuracy.{ext}",dpi=320, metadata={"Date": None} if ext == "svg" else {})

    svg = out / "full_accuracy.svg"
    svg.write_text("".join(line.rstrip() + "\n" for line in svg.read_text().splitlines()))
    plt.close(fig)


if __name__ == "__main__":
    import csv
    with (out.parent / "reports/dabstep_full_comparison.csv").open() as f:
        plot(list(csv.DictReader(f)))
