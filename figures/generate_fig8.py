"""Draw the two authoritative Figure 8 panels from the primary station inputs."""
from argparse import ArgumentParser
from pathlib import Path
from tempfile import TemporaryDirectory

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from PIL import Image, ImageCms

COLORS = {"present": "#007659", "uncertain": "#a65906", "none": "#36638a"}
SHAPES = {"present": "o", "uncertain": "^", "none": "s"}
LABELS = {"present": "Present", "uncertain": "Uncertain", "none": "None coded"}
INK = "#20242b"
MM = 1 / 25.4
plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Arial", "Liberation Sans", "DejaVu Sans"],
    "font.size": 9, "axes.labelsize": 9.5, "axes.titlesize": 10.5, "xtick.labelsize": 8.5,
    "ytick.labelsize": 8.5, "axes.linewidth": .65, "legend.fontsize": 8.5,
    "axes.labelcolor": INK, "text.color": INK, "xtick.color": INK, "ytick.color": INK,
    "svg.fonttype": "none", "pdf.fonttype": 42, "savefig.facecolor": "white",
})


def panel(fig, x, y, letter, name, height):
    fig.text(x / 180, y / height, letter, size=12, weight="bold", va="baseline")
    fig.text((x + 5.7) / 180, y / height, name, size=10, weight="bold", va="baseline")


def axes_at(fig, x, y, w, h, height):
    return fig.add_axes([x / 180, y / height, w / 180, h / height])


def roc_coordinates(rows, inclusive):
    cohort = rows if inclusive else rows.loc[rows.camera_category.ne("uncertain")]
    y = cohort.camera_category.ne("none").to_numpy()
    d = cohort.nearest_annotation_distance_m.to_numpy()
    order = np.argsort(d, kind="stable")
    u = y[order]
    ends = np.r_[np.flatnonzero(np.diff(d[order])), len(d)-1]
    return np.r_[0, (~u).cumsum()[ends] / (~u).sum()], np.r_[0, u.cumsum()[ends] / u.sum()]


def distance_roc(reference, nearest):
    height = 85
    fig = plt.figure(figsize=(180 * MM, height * MM))
    panel(fig, 2, 79, "a", "Nearest manual annotation", height)
    panel(fig, 92, 79, "b", "Station-level ROC", height)
    ax = axes_at(fig, 16, 17, 68, 56, height)
    for i, (cat, label) in enumerate(LABELS.items()):
        values = nearest.loc[nearest.camera_category.eq(cat), "nearest_annotation_distance_m"].to_numpy()
        # Alternate horizontal offsets to separate observations with close distances.
        order = np.argsort(values)
        jitter = np.resize([0, -.10, .10, -.19, .19], len(values))
        ax.scatter(i + jitter, values[order], marker=SHAPES[cat], c=COLORS[cat], s=23,
                   edgecolors="white", linewidths=.45, zorder=3)
        median = np.median(values)
        ax.plot([i-.23, i+.23], [median, median], color=INK, lw=1.5, zorder=4)
    ax.set(xlim=(-.43, 2.43), yscale="log", ylim=(.025, 60), ylabel="Horizontal distance (m)",
           xticks=range(3), xticklabels=["Present\n(n = 9)", "Uncertain\n(n = 12)", "None coded\n(n = 28)"],
           yticks=[.03, .1, .3, 1, 3, 10, 30], yticklabels=["0.03", "0.1", "0.3", "1", "3", "10", "30"])
    ax.minorticks_off()
    ax.grid(axis="y", color="#e0e3e5", lw=.55)
    ax.set_axisbelow(True)
    bx = axes_at(fig, 107, 17, 69, 56, height)
    metrics = pd.read_csv(reference).query("cohort == 'primary_swath' and annotation_tier == 'all'")
    for inclusive, style, color in [(False, "-", "#144365"), (True, "--", "#a65906")]:
        group = "inclusive" if inclusive else "strict"
        v = metrics.loc[metrics.interpretation.eq(group)].iloc[0]
        x, y = roc_coordinates(nearest, inclusive)
        bx.plot(x, y, ls=style, color=color, lw=1.65,
                label=f"{group.title()} (AUC {v.ROC_AUC:.3f})", zorder=3)
    bx.plot([0, 1], [0, 1], color="#80868c", ls=":", lw=.8, zorder=1)
    bx.set(xlim=(-.022, 1.022), ylim=(-.022, 1.022), xlabel="1 − specificity", ylabel="Sensitivity",
           xticks=np.linspace(0, 1, 6), yticks=np.linspace(0, 1, 6))
    bx.grid(color="#e0e3e5", lw=.55)
    bx.set_axisbelow(True)
    bx.legend(loc="lower right", frameon=True, facecolor="white", edgecolor="none", framealpha=1)
    for axis in (ax, bx):
        axis.spines[["top", "right"]].set_visible(False)
        axis.tick_params(length=3)
    return fig


def export(fig, out, name, qa):
    profile = ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes()
    fig.savefig(out / f"{name}.svg", dpi=600)
    fig.savefig(out / f"{name}.pdf", dpi=600)
    with TemporaryDirectory() as tmp:
        source = Path(tmp) / "full.png"
        fig.savefig(source, dpi=600)
        with Image.open(source) as rendered:
            im = rendered.convert("RGB")
            im.save(out / f"{name}.tif", compression="tiff_lzw", dpi=(600, 600), icc_profile=profile)
            width = 1700
            im.resize((width, round(width*im.height/im.width)), Image.Resampling.LANCZOS).save(
                out / f"{name}_preview.png", icc_profile=profile)
            for mm in (180, 152.4):
                width = round(mm / 25.4 * 150)
                sample = im.resize((width, round(width*im.height/im.width)), Image.Resampling.LANCZOS)
                sample.save(qa / f"{name}_{mm}mm_colour.png", dpi=(150, 150), icc_profile=profile)
                sample.convert("L").save(qa / f"{name}_{mm}mm_grayscale.png", dpi=(150, 150))
    plt.close(fig)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--field-data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    nearest = pd.read_csv(args.field_data / "station_proximity_scores.csv").sort_values("bootstrap_order")
    if nearest.camera_category.value_counts().to_dict() != {"present": 9, "uncertain": 12, "none": 28}:
        raise ValueError("Figure 8 expects the archived all-tier primary cohort.")
    figure = distance_roc(args.field_data / "roc_auc.csv", nearest)
    args.out.mkdir(parents=True, exist_ok=False)
    qa = args.out / "qa"
    qa.mkdir()
    export(figure, args.out, "Figure_8_Optional", qa)


if __name__ == "__main__":
    main()
