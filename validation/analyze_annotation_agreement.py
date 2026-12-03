"""Recompute Table 2 on the released, fixed 240-frame sample."""

from argparse import ArgumentParser
import csv
import json
from pathlib import Path

import numpy as np
from scipy.optimize import linear_sum_assignment

RIDS = [f"R{i:04d}" for i in range(1, 241)]
THRESHOLDS = (0.30, 0.50, 0.70)
ITERATIONS = 10_000
BOOTSTRAP_SEED = 20261118
COMPARISONS = {"SY_vs_HK": ("SY", "HK"), "SY_vs_Original": ("SY", "Original"),
               "HK_vs_Original": ("HK", "Original")}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def write_csv(path, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def indexed(rows):
    require([row["anonymous_id"] for row in rows] == RIDS, "Unexpected R-ID list/order")
    return {row["anonymous_id"]: row for row in rows}


def corners(box):
    x, y, w, h = box
    return np.array((x - w / 2, y - h / 2, x + w / 2, y + h / 2))


def read_boxes(folder):
    require(sorted(p.stem for p in folder.glob("R*.txt")) == RIDS, f"Invalid R-ID set in {folder}")
    labels = {}
    for rid in RIDS:
        boxes = []
        for line in (folder / f"{rid}.txt").read_text(encoding="utf-8-sig").splitlines():
            if not line.strip():
                continue
            cls, *tokens = line.split()
            require(cls == "0" and len(tokens) == 4, f"Unexpected class or format in {folder}/{rid}")
            box = tuple(map(float, tokens))
            limits = corners(box)
            require(np.isfinite(limits).all() and min(box[2:]) > 0
                    and limits.min() >= -1e-9 and limits.max() <= 1 + 1e-9,
                    f"Invalid box extent in {folder}/{rid}")
            boxes.append(box)
        labels[rid] = boxes
    return labels


def match(first, second):
    if not first or not second:
        return []
    a, b = np.array([corners(box) for box in first]), np.array([corners(box) for box in second])
    overlap = np.maximum(0, np.minimum(a[:, None, 2:], b[None, :, 2:]) -
                         np.maximum(a[:, None, :2], b[None, :, :2])).prod(axis=-1)
    area_a, area_b = (a[:, 2:] - a[:, :2]).prod(axis=1), (b[:, 2:] - b[:, :2]).prod(axis=1)
    iou = overlap / (area_a[:, None] + area_b[None, :] - overlap)
    i, j = linear_sum_assignment(1 - iou)
    return [(int(a), int(b), float(iou[a, b])) for a, b in zip(i, j)]


def ci(values):
    result = np.percentile(values[np.isfinite(values)], [2.5, 97.5])
    return result.tolist()


def presence(count_a, count_b):
    a, b = count_a > 0, count_b > 0
    pp = (a & b).sum(axis=-1)
    pn = (a & ~b).sum(axis=-1)
    np_ = (~a & b).sum(axis=-1)
    nn = (~a & ~b).sum(axis=-1)
    n = a.shape[-1]
    observed = (pp + nn) / n
    expected = ((pp + pn) * (pp + np_) + (nn + np_) * (nn + pn)) / n**2
    with np.errstate(invalid="ignore", divide="ignore"):
        kappa = (observed - expected) / (1 - expected)
    return observed, kappa, (pp, pn, np_, nn)


def icc_a1(matrix):
    """Two-way random-effects ANOVA, absolute agreement of a single count."""
    n, k = matrix.shape[-2:]
    rows = matrix.mean(axis=-1, keepdims=True)
    raters = matrix.mean(axis=-2, keepdims=True)
    grand = matrix.mean(axis=(-2, -1), keepdims=True)
    ms_frame = k * ((rows - grand)**2).sum(axis=(-2, -1)) / (n - 1)
    ms_rater = n * ((raters - grand)**2).sum(axis=(-2, -1)) / (k - 1)
    ms_error = ((matrix - rows - raters + grand)**2).sum(axis=(-2, -1)) / ((n - 1) * (k - 1))
    return (ms_frame - ms_error) / (ms_frame + (k - 1) * ms_error
                                    + k * (ms_rater - ms_error) / n)


def box_metrics(assignments, a, b, boot, threshold):
    pairs = [[v for v in frame if v[2] >= threshold] for frame in assignments]
    counts = np.array([len(frame) for frame in pairs])
    pooled_ious = [(match_iou, frame_i) for frame_i, frame in enumerate(pairs)
                   for _, _, match_iou in frame]
    ious = np.array([iou for iou, _ in pooled_ious])
    boot_match_counts = counts[boot].sum(axis=1)
    boot_boxes = (a + b)[boot].sum(axis=1)
    # Give every matched box the multiplicity of its bootstrap frame. The two
    # middle order statistics then yield the same median as explicitly pooling.
    frame_multiplicities = np.zeros((len(boot), len(a)), dtype=np.int16)
    np.add.at(frame_multiplicities, (np.arange(len(boot))[:, None], boot), 1)
    order = ious.argsort()
    frame_ids = np.array([frame_i for _, frame_i in pooled_ious])[order]
    cumulative = frame_multiplicities[:, frame_ids].cumsum(axis=1, dtype=np.int16)
    low = (cumulative > (boot_match_counts[:, None] - 1) // 2).argmax(axis=1)
    high = (cumulative > boot_match_counts[:, None] // 2).argmax(axis=1)
    boot_median = (ious[order[low]] + ious[order[high]]) / 2
    boot_median[boot_match_counts == 0] = np.nan
    with np.errstate(divide="ignore", invalid="ignore"):
        boot_f1 = 2 * boot_match_counts / boot_boxes
    matched = int(counts.sum())
    return {"matched": matched, "unmatched_first": int(a.sum()) - matched,
            "unmatched_second": int(b.sum()) - matched,
            "f1": 2 * matched / int((a + b).sum()), "f1_ci": ci(boot_f1),
            "matched_median": float(np.median(ious)), "matched_median_ci": ci(boot_median)}


def write_table(path, summary):
    presence_metrics = summary["frame_presence"]
    box_metrics_by_compare = summary["object_f1_and_iou"]
    inter = box_metrics_by_compare["SY_vs_HK"]
    primary = inter["0.50"]
    icc = summary["object_count_icc_a1"]
    rows = []

    def add(category, metric, value, interval=""):
        rows.append({"Evaluation category": category, "Metric": metric, "Result": value,
                     "95% confidence interval": interval})

    def interval(bounds, percent=False):
        return "–".join(f"{v:.2%}" if percent else f"{v:.4f}" for v in bounds)

    sample = "Sample composition"
    for label, key in (("Frames", "frames"), ("Recording file IDs", "recording_ids"),
                       ("Originally annotated frames", "originally_annotated"),
                       ("Originally unlabelled frames", "originally_unlabelled")):
        add(sample, label, summary[key])
    for label, key in (("Original reference", "Original"), ("S.Y.C.", "SY"), ("H.K.C.", "HK")):
        add("Annotation counts", f"Bounding boxes, {label}", summary["boxes"][key])
    frame = "Frame-level agreement"
    for label, key in (("Both annotators drew boxes", "both_positive"),
                       ("Neither annotator drew a box", "both_negative"),
                       ("S.Y.C. alone drew a box", "first_positive_second_negative"),
                       ("H.K.C. alone drew a box", "first_negative_second_positive")):
        add(frame, label, presence_metrics[key])
    n_agree = presence_metrics["both_positive"] + presence_metrics["both_negative"]
    add(frame, "Percentage agreement",
        f"{n_agree}/{summary['frames']} ({presence_metrics['agreement']:.2%})",
        interval(presence_metrics["agreement_ci"], percent=True))
    add(frame, "Cohen’s κ", f"{presence_metrics['kappa']:.4f}", interval(presence_metrics["kappa_ci"]))
    for t, data in inter.items():
        add("Object-level agreement", f"F1 at IoU ≥ {t}", f"{data['f1']:.4f}", interval(data["f1_ci"]))
    add("Object-level agreement", "Median matched-box IoU (IoU ≥ 0.50)",
        f"{primary['matched_median']:.4f}", interval(primary["matched_median_ci"]))
    add("Object-count agreement", "ICC(A,1)", f"{icc['point']:.4f}", interval(icc["ci"]))
    for name, key in (("S.Y.C.", "SY_vs_Original"), ("H.K.C.", "HK_vs_Original")):
        data = box_metrics_by_compare[key]["0.50"]
        add("Concordance with original", f"{name} vs original, F1 at IoU ≥ 0.50",
            f"{data['f1']:.4f}", interval(data["f1_ci"]))
    write_csv(path, rows)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--sample", type=Path, required=True,
                        help="Extracted annotation_reproducibility folder")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    sample = indexed(read_csv(args.sample / "sample.csv"))
    labels = {name: read_boxes(args.sample / "labels" / name)
              for name in ("SY", "HK", "Original")}
    for name, boxes in labels.items():
        for rid, values in boxes.items():
            require(len(values) == int(sample[rid][f"boxes_{name}"]),
                    f"Sample count differs from label rows for {name}/{rid}")
    counts = {rater: np.array([len(boxes[rid]) for rid in RIDS]) for rater, boxes in labels.items()}
    boot = np.random.default_rng(BOOTSTRAP_SEED).integers(
        0, len(RIDS), size=(ITERATIONS, len(RIDS)), dtype=np.int32)
    sy, hk = counts["SY"], counts["HK"]
    agreement, kappa, cells = presence(sy, hk)
    b_agreement, b_kappa, _ = presence(sy[boot], hk[boot])
    presence_result = dict(zip(("both_positive", "first_positive_second_negative",
                                "first_negative_second_positive", "both_negative"), map(int, cells)))
    presence_result.update(agreement=float(agreement), kappa=float(kappa),
                           agreement_ci=ci(b_agreement), kappa_ci=ci(b_kappa))
    count_matrix = np.column_stack((sy, hk)).astype(float)
    icc = {"point": float(icc_a1(count_matrix)), "ci": ci(icc_a1(count_matrix[boot]))}
    metrics = {}
    for name, (first, second) in COMPARISONS.items():
        assignments = [match(labels[first][rid], labels[second][rid]) for rid in RIDS]
        metrics[name] = {f"{t:.2f}": box_metrics(assignments, counts[first], counts[second], boot, t)
                         for t in THRESHOLDS}

    summary = {
        "frames": len(RIDS),
        "recording_ids": len({row["recording_id"] for row in sample.values()}),
        "originally_annotated": int((counts["Original"] > 0).sum()),
        "originally_unlabelled": int((counts["Original"] == 0).sum()),
        "boxes": {rater: int(values.sum()) for rater, values in counts.items()},
        "frame_presence": presence_result,
        "object_f1_and_iou": metrics,
        "object_count_icc_a1": icc,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    write_table(args.out / "table2_source_data.csv", summary)
    (args.out / "analysis_summary.json").write_text(json.dumps(summary, indent=2) + "\n")


if __name__ == "__main__":
    main()
