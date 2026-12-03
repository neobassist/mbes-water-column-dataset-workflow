"""Draw the archived Reviewer 3 Figure R3-1 from frozen substrate tables."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import pandas as pd

FIRST = "nearest_annotation_distance_m"
CAMERA = "camera_category"
OBSERVATIONS = {"present": "Present", "uncertain": "Uncertain", "none": "None coded"}
SUBSTRATES = ("Rocky", "Sedimentary", "Mixed", "Uncertain")
SUBSETS = {"A": "Full eligible set", "B": "Rocky", "C": "Rocky + Mixed",
           "D": "High-confidence Rocky + Mixed"}
COLOR = {"present": "#166767", "uncertain": "#a65b14", "none": "#5a6675"}


def make_figure(out, counts, roc, subsets):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.lines import Line2D
    from matplotlib.ticker import FixedLocator, FixedFormatter

    rc = {"font.family": "DejaVu Sans", "font.size": 8, "axes.labelcolor": "#233243",
          "axes.edgecolor": "#90a0ab", "xtick.color": "#233243", "ytick.color": "#233243",
          "text.color": "#162638", "pdf.fonttype": 42}
    with plt.rc_context(rc):
        fig, axes = plt.subplots(2, 2, figsize=(9.2, 6.1), layout="constrained",
                                 gridspec_kw={"width_ratios": [1, 1.14]})
        fig.get_layout_engine().set(h_pad=.14, w_pad=.13, hspace=.07, wspace=.07)
        fig.suptitle("Substrate-stratified station sensitivity", x=.03, ha="left",
                     fontsize=15, fontweight="bold")
        for ax, title in zip(axes.flat, ("a  Substrate and vegetation counts", "b  Rocky stations",
                                        "c  Rocky + Mixed stations", "d  Descriptive ROC-AUC"), strict=True):
            ax.set_title(title, loc="left", fontsize=10, fontweight="bold", pad=9)
            ax.spines[["top", "right", "left"]].set_visible(False)
            ax.tick_params(axis="both", length=0)

        a = axes[0, 0]
        grid = counts.loc[list(SUBSTRATES), list(OBSERVATIONS.values())].to_numpy()
        a.imshow(grid, cmap="Blues", vmin=0, vmax=max(1, int(grid.max()) * 1.22), aspect="auto")
        a.set_xticks(range(3), OBSERVATIONS.values())
        a.set_yticks(range(4), SUBSTRATES)
        a.set_xticks(np.arange(-.5, 3, 1), minor=True)
        a.set_yticks(np.arange(-.5, 4, 1), minor=True)
        a.grid(which="minor", color="white", linewidth=1.8)
        a.tick_params(which="minor", bottom=False, left=False)
        a.spines["bottom"].set_visible(False)
        for i, j in np.ndindex(grid.shape):
            a.text(j, i, str(grid[i, j]), ha="center", va="center", fontweight="bold",
                   color="white" if grid[i, j] > .63 * grid.max() else "#1b3349")
        a.set_xlabel("Archived vegetation observation")

        distance_max = subsets["A"][FIRST].max()
        upper = max(11, distance_max * 1.22)
        ticks = [x for x in (0, .2, .5, 1, 2, 5, 10, 20, 50) if x < upper]
        for key, ax in (("B", axes[0, 1]), ("C", axes[1, 0])):
            labels = []
            for position, (code, label) in enumerate(OBSERVATIONS.items()):
                sample = subsets[key].loc[subsets[key][CAMERA].eq(code), FIRST].sort_values(kind="stable")
                labels.append(f"{label}  ({len(sample)})")
                offsets = np.resize([0, .15, -.15, .29, -.29, .07, -.07, .22, -.22], len(sample))
                if len(sample):
                    ax.scatter(sample, position + offsets, s=22, zorder=3, color=COLOR[code],
                               edgecolors="white", linewidth=.45, alpha=.94)
            ax.set_yticks(range(3), labels)
            ax.set_ylim(2.48, -.48)
            ax.set_xscale("symlog", linthresh=1)
            ax.set_xlim(-.05, upper)
            ax.xaxis.set_major_locator(FixedLocator(ticks))
            ax.xaxis.set_major_formatter(FixedFormatter([f"{x:g}" for x in ticks]))
            ax.minorticks_off()
            ax.grid(axis="x", color="#dce5eb", linewidth=.7)
            ax.set_xlabel("Nearest annotation distance (m, log scale above 1 m)")

        d = axes[1, 1]
        d.set_yticks(range(4), ["Full set", "Rocky", "Rocky + Mixed", "High-conf. Rocky + Mixed"])
        d.set_ylim(3.52, -.62)
        d.set_xlim(-.025, 1.54)
        d.set_xticks([0, .25, .5, .75, 1], ["0", "0.25", "0.50", "0.75", "1.00"])
        d.axvline(.5, color="#abb8c2", linewidth=.9, linestyle="--")
        d.spines["bottom"].set_bounds(0, 1)
        styles = {"strict": ("#166767", "o", -.16), "inclusive": ("#a65b14", "s", .16)}
        d.text(1.27, -.53, "AUC   ·   n+ / n−", ha="center", va="center", fontsize=7)
        for row in roc.itertuples(index=False):
            color, marker, offset = styles[row.interpretation]
            y = list(SUBSETS).index(row.subset) + offset
            if np.isfinite(row.ROC_AUC):
                d.hlines(y, row.CI95_low, row.CI95_high, color=color, linewidth=1.2)
                d.scatter(row.ROC_AUC, y, s=27, color=color, marker=marker, zorder=3)
                value = f"{row.ROC_AUC:.3f}"
            else:
                value = "NA"
            d.text(1.27, y, f"{value}   ·   {row.positive_N} / {row.negative_N}", color=color,
                   ha="center", va="center", fontsize=7)
        handles = [Line2D([], [], color=color, marker=marker, markersize=4, linewidth=1,
                          label=label.capitalize()) for label, (color, marker, _) in styles.items()]
        d.legend(handles=handles, loc="lower left", bbox_to_anchor=(0, -.32),
                 frameon=False, ncols=2, borderaxespad=0)
        d.set_xlabel("ROC-AUC (95% station-bootstrap interval)")
        fig.savefig(out / "Substrate_Sensitivity_Figure.pdf", metadata={"CreationDate": None})
        fig.savefig(out / "Substrate_Sensitivity_Figure.png", dpi=300)
        plt.close(fig)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--substrate-data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    source = args.substrate_data
    counts = pd.read_csv(source / "Substrate_Observation_Crosstab.csv").set_index("substrate_category")
    roc = pd.read_csv(source / "Substrate_ROC_Summary.csv", float_precision="round_trip")
    stations = pd.read_csv(source / "Substrate_Station_Analysis.csv", float_precision="round_trip")
    subsets = {key: stations.loc[stations[f"in_subset_{key}"].eq(True)] for key in SUBSETS}
    if [len(subsets[key]) for key in SUBSETS] != [49, 20, 33, 21]:
        raise ValueError("The Figure R3-1 subset sizes differ from the frozen source.")
    args.out.mkdir(parents=True, exist_ok=False)
    make_figure(args.out, counts, roc, subsets)


if __name__ == "__main__":
    main()
