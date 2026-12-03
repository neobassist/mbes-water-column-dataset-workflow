"""Draw the corrected Figure 5 from the two supplied source tables."""
from argparse import ArgumentParser
import csv
import io
from pathlib import Path

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.ticker import FixedLocator, FuncFormatter, MaxNLocator, NullLocator
import numpy as np
from PIL import Image, PngImagePlugin

TITLE = "Image-space annotation characteristics and temporal redundancy of the water-column dataset"
FIGURE = "annotation_characteristics_and_redundancy"


def read_csv(path):
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream))


def render_figure(hist_rows, ping_rows, output_dir):
    rc = {
        "font.family": "DejaVu Sans",
        "font.size": 8.5,
        "axes.labelsize": 9,
        "axes.labelpad": 5,
        "axes.edgecolor": "#3B4952",
        "axes.linewidth": .7,
        "axes.labelcolor": "#17242D",
        "xtick.labelsize": 8.2,
        "ytick.labelsize": 8.2,
        "xtick.color": "#3B4952",
        "ytick.color": "#3B4952",
        "xtick.major.size": 3,
        "ytick.major.size": 3,
        "text.color": "#17242D",
        "axes.spines.top": False,
        "axes.spines.right": False,
        "pdf.fonttype": 42,
        "svg.fonttype": "path",
        "figure.facecolor": "white",
        "axes.facecolor": "white",
    }
    with plt.rc_context(rc):
        fig, grid = plt.subplots(2, 2, figsize=(180 / 25.4, 134 / 25.4))
        fig.subplots_adjust(left=.115, right=.975, bottom=.13, top=.93, wspace=.40, hspace=.58)
        panel_axes = grid.ravel()
        for letter, ax in zip("abcd", panel_axes, strict=True):
            ax.text(0, 1.045, f"({letter})", transform=ax.transAxes,
                    fontsize=10.2, fontweight="bold", va="bottom")
            ax.grid(axis="y", color="#DCE4E8", linewidth=.6)
            ax.set_axisbelow(True)

        hist_style = {
            "a": ("Box width (pixels)", [1, 2, 5, 10, 20, 50, 100], 1),
            "b": ("Box height (pixels)", [1, 2, 5, 10, 20, 50, 100, 200], 1),
            "c": ("Pixel-space aspect ratio (width / height)", [.025, .05, .1, .2, .5, 1, 2, 4], 4),
        }
        median_color = "#914119"
        for letter, ax in zip("abc", panel_axes[:3], strict=True):
            xlabel, ticks, decimals = hist_style[letter]
            rows = [row for row in hist_rows if row["panel"] == letter]
            edges = np.array([float(row["left_edge"]) for row in rows] + [float(rows[-1]["right_edge"])])
            frequency = np.array([float(row["frequency_percent"]) for row in rows])
            median = float(rows[0]["median"])
            ax.bar(edges[:-1], frequency, align="edge", width=np.diff(edges),
                   color="#659DB7", edgecolor="#315F73", linewidth=.42)
            ax.axvline(median, ymax=.82, color=median_color, linewidth=1.35, linestyle=(0, (4, 2)))
            ax.set(xscale="log", xlim=(edges[0], edges[-1]), ylim=(0, 1.29 * frequency.max()),
                   xlabel=xlabel, ylabel="Annotations per bin (%)")
            ax.xaxis.set_major_locator(FixedLocator(ticks))
            ax.xaxis.set_major_formatter(FuncFormatter(lambda value, _: f"{value:g}"))
            ax.xaxis.set_minor_locator(NullLocator())
            ax.yaxis.set_major_locator(MaxNLocator(nbins=5, integer=True))
            handle = Line2D([0], [0], color=median_color, linewidth=1.35, linestyle=(0, (4, 2)))
            ax.legend([handle], [f"Median {median:.{decimals}f}"], loc="upper left",
                      frameon=False, borderaxespad=.55, handlelength=1.65, fontsize=8.2)

        ax = panel_axes[3]
        plotted = [row for row in ping_rows if row["delta_assigned_ping"] != "QC-excluded"]
        percents = [float(row["percent_ssim_ge_0_95"]) for row in plotted]
        locations = [0, 1, 2]
        labels = [f'{row["delta_assigned_ping"]}\n(n = {int(row["n_pairs"]):,})' for row in plotted]
        ax.bar(locations, percents, width=.60, color="#45877F", edgecolor="#2B625C", linewidth=.55)
        for x, value in zip(locations, percents, strict=True):
            ax.text(x, value + 1.1, f"{value:.2f}%", ha="center", va="bottom")
        ax.set(ylim=(0, 50), xlim=(-.53, 2.53), xlabel="Difference in assigned ping ID",
               ylabel="Fan SSIM ≥ 0.95 (%)")
        ax.set_xticks(locations, labels)
        ax.set_yticks(np.arange(0, 51, 10))

        for fmt in ("pdf", "svg"):
            fig.savefig(output_dir / f"{FIGURE}.{fmt}", facecolor="white", metadata={"Title": TITLE})
        with io.BytesIO() as canvas:
            fig.savefig(canvas, format="png", dpi=600, facecolor="white")
            canvas.seek(0)
            with Image.open(canvas) as rendered:
                rgb = rendered.convert("RGB")
                metadata = PngImagePlugin.PngInfo()
                metadata.add_text("Title", TITLE)
                rgb.save(output_dir / f"{FIGURE}.png", dpi=(600, 600), pnginfo=metadata)
                rgb.save(output_dir / f"{FIGURE}.tiff", dpi=(600, 600), compression="tiff_lzw")
        plt.close(fig)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    render_figure(read_csv(args.source / "figure_histograms.csv"),
                  read_csv(args.source / "figure_ssim_by_ping.csv"), args.out)


if __name__ == "__main__":
    main()
