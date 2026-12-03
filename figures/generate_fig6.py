"""Draw the fixed Figure 6 panels from staged images and archived figure sources."""
from argparse import ArgumentParser
from contextlib import ExitStack
import csv
from hashlib import sha256
import io
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
import numpy as np
from PIL import Image, ImageCms

WIDTH_MM, HEIGHT_MM, DPI = 180, 125, 600
STEM = "2026_Sci.Data_Fig06"
INK = "#132431"
HALO = "#102032"
COLORS = {"SY": "#00E5FF", "HK": "#FF902E"}
STYLES = {"SY": "-", "HK": (0, (3.5, 2.6))}
NAMES = {"SY": "S.Y.C.", "HK": "H.K.C."}
BORDER = "#C4CFD5"


def draw_image(fig, im, bounds, center_x, center_y, max_w, max_h):
    x0, y0, x1, y1 = bounds
    w, h = x1 - x0, y1 - y0
    scale = min(max_w / w, max_h / h)
    dw, dh = w * scale, h * scale
    axes = fig.add_axes(((center_x - dw / 2) / WIDTH_MM, (center_y - dh / 2) / HEIGHT_MM,
                         dw / WIDTH_MM, dh / HEIGHT_MM))
    axes.imshow(np.asarray(im.crop(bounds)), extent=(x0, x1, y1, y0), interpolation="none")
    axes.set(xticks=[], yticks=[], xlim=(x0, x1), ylim=(y1, y0))
    for spine in axes.spines.values():
        spine.set_color(BORDER)
        spine.set_linewidth(0.55)
    return axes


def outline(axes, bounds, style, color, width, layer):
    x0, y0, x1, y1 = bounds
    axes.add_patch(Rectangle((x0, y0), x1 - x0, y1 - y0, fill=False, edgecolor=color,
                             linestyle=style, linewidth=width, joinstyle="round", zorder=layer))


def txt(fig, x, y, value, **kwargs):
    fig.text(x / WIDTH_MM, y / HEIGHT_MM, value, color=INK, va="center", **kwargs)


def bottom_legend(fig):
    y = 4.7
    line_start = {"SY": 24, "HK": 71.5}
    for rater, x in line_start.items():
        span = (x / WIDTH_MM, (x + 12) / WIDTH_MM)
        height = (y / HEIGHT_MM,) * 2
        for color, width in [(HALO, 1.9), (COLORS[rater], 1.1)]:
            fig.add_artist(Line2D(span, height, color=color, lw=width,
                                  linestyle=STYLES[rater], transform=fig.transFigure))
        txt(fig, x + 15, y, NAMES[rater], fontsize=9.8)
    fig.patches.append(Rectangle((119 / WIDTH_MM, (y - 1.6) / HEIGHT_MM),
                                  5.3 / WIDTH_MM, 3.2 / HEIGHT_MM,
                                  transform=fig.transFigure, fc="white", ec=INK, lw=0.9))
    txt(fig, 127, y, "Enlarged region", fontsize=9.8)


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def agreed(rows, field):
    values = {r[field] for r in rows}
    if len(values) != 1:
        raise ValueError(f"Panel rows disagree on {field}.")
    return values.pop()


def rectangle(row, prefix, cast):
    return tuple(cast(row[f"{prefix}_{edge}_px"]) for edge in ("left", "top", "right", "bottom"))


def panel(fig, case, rows, im, column_x, top_y):
    letter, rid = case["panel"], case["anonymous_id"]
    fan = rectangle(rows[0], "overview", int)
    detail = rectangle(rows[0], "detail", int)
    for row in rows:
        if (row["anonymous_id"], row["recording_file_id"], row["matched_iou"]) != (
                rid, case["recording_file_id"], case["matched_iou"]):
            raise ValueError(f"Figure 6 case and source keys disagree: {rid}")
        if rectangle(row, "overview", int) != fan or rectangle(row, "detail", int) != detail:
            raise ValueError(f"Figure 6 rows disagree on crop coordinates: {rid}")
    w, h = im.size
    if ((w, h) != (int(agreed(rows, "source_width_px")), int(agreed(rows, "source_height_px")))
            or not (0 <= fan[0] <= detail[0] < detail[2] <= fan[2] <= w
                    and 0 <= fan[1] <= detail[1] < detail[3] <= fan[3] <= h)):
        raise ValueError(f"Invalid source image or crop extent: {rid}")

    txt(fig, column_x, top_y, f"({letter})", fontsize=12, weight="bold")
    txt(fig, column_x + 8.4, top_y, case["case"], fontsize=11.3, weight="bold")
    status = (f"IoU {float(case['matched_iou']):.3f}" if case["matched_iou"] else
              f"{case['absent_annotator']} drew no box")
    txt(fig, column_x, top_y - 5.6, f"{rid}  ·  File {case['recording_file_id']}  ·  {status}", fontsize=9.8)

    overview = draw_image(fig, im, fan, column_x + 21, top_y - 30.2, 42, 40)
    inset = draw_image(fig, im, detail, column_x + 64.7, top_y - 30.2, 40, 36)
    outline(overview, detail, "-", "white", 2.3, 3)
    outline(overview, detail, "-", INK, 0.95, 4)
    for rater, name in NAMES.items():
        annotations = [r for r in rows if r["annotator"] == name and r["annotated"] == "yes"]
        if len(annotations) != int(case[f"{rater.lower()}_boxes"]):
            raise ValueError(f"Figure 6 box count differs from the archived case: {rid}/{rater}")
        for row in sorted(annotations, key=lambda r: int(r["box_index_1based"])):
            bounds = rectangle(row, "box", float)
            base = 4 if rater == "SY" else 6
            outline(inset, bounds, STYLES[rater], HALO, 2.0 if rater == "SY" else 1.66, base)
            outline(inset, bounds, STYLES[rater], COLORS[rater], 1.15 if rater == "SY" else 1.02, base + 1)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True, help="Figure 6 source tables")
    parser.add_argument("--sample", type=Path, required=True, help="Archived 240-frame sample CSV")
    parser.add_argument("--archives", type=Path, required=True, help="Folder containing images_part01–03.zip")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--icc", type=Path, help="Optional sRGB ICC profile for TIFF and preview")
    args = parser.parse_args()
    cases = sorted(records(args.source / "figure6_case_selection.csv"), key=lambda r: r["panel"])
    source = records(args.source / "figure6_source_data.csv")
    sample = {r["anonymous_id"]: r for r in records(args.sample)}
    if [r["panel"] for r in cases] != list("abcd") or len({r["anonymous_id"] for r in cases}) != 4:
        raise ValueError("Expected the four distinct archived Figure 6 panels.")
    mpl.rcParams.update({"font.family": ["DejaVu Sans"], "svg.fonttype": "none",
                         "pdf.fonttype": 42, "lines.scale_dashes": False})
    fig = plt.figure(figsize=(WIDTH_MM / 25.4, HEIGHT_MM / 25.4), facecolor="white")
    with ExitStack() as stack:
        archives = [stack.enter_context(ZipFile(args.archives / f"images_part{i:02d}.zip")) for i in range(1, 4)]
        paths = [(archive, set(archive.namelist())) for archive in archives]
        for case, (x, y) in zip(cases, [(3.2, 120.0), (92.2, 120.0), (3.2, 63.2), (92.2, 63.2)], strict=True):
            row = sample[case["anonymous_id"]]
            part = [archive for archive, names in paths if row["image_relative_path"] in names]
            if len(part) != 1 or row["recording_id"] != case["recording_file_id"]:
                raise ValueError(f"Missing, duplicate, or inconsistent archive member for {case['anonymous_id']}")
            data = part[0].read(row["image_relative_path"])
            rows = [r for r in source if r["panel"] == case["panel"]]
            if sha256(data).hexdigest() != row["jpeg_sha256"] or row["jpeg_sha256"] != agreed(rows, "image_sha256"):
                raise ValueError(f"Figure 6 JPEG hash mismatch: {case['anonymous_id']}")
            with Image.open(io.BytesIO(data)) as im:
                panel(fig, case, rows, im, x, y)
    bottom_legend(fig)
    args.out.mkdir(parents=True, exist_ok=False)
    pdf = args.out / f"{STEM}.pdf"
    svg = args.out / f"{STEM}.svg"
    tiff = args.out / f"{STEM}_print.tif"
    png = args.out / f"{STEM}_preview.png"
    fig.savefig(svg, metadata={"Title": "Annotation reproducibility", "Date": None})
    fig.savefig(pdf, metadata={"Title": "Annotation reproducibility", "CreationDate": None})
    plt.close(fig)

    px = tuple(round(mm / 25.4 * DPI) for mm in (WIDTH_MM, HEIGHT_MM))
    with TemporaryDirectory() as temp:
        prefix = str(Path(temp) / "render")
        # The PDF embeds the source crops with image interpolation disabled.
        subprocess.run(["pdftoppm", "-png", "-singlefile", "-scale-to-x", str(px[0]),
                        "-scale-to-y", str(px[1]), pdf, prefix], check=True)
        profile = (args.icc.read_bytes() if args.icc else
                   ImageCms.ImageCmsProfile(ImageCms.createProfile("sRGB")).tobytes())
        if "srgb" not in ImageCms.getProfileDescription(ImageCms.getOpenProfile(io.BytesIO(profile))).lower():
            raise ValueError("TIFF profile is not identified as sRGB.")
        with Image.open(prefix + ".png") as raster:
            rgb = raster.convert("RGB")
            rgb.save(tiff, compression="tiff_lzw", dpi=(DPI, DPI), icc_profile=profile)
            rgb.thumbnail((1800, 1250), Image.Resampling.LANCZOS)
            rgb.save(png, icc_profile=profile, optimize=True)



if __name__ == "__main__":
    main()
