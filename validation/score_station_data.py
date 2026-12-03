"""Recompute archived field metrics from the candidate station scores."""
from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import pandas as pd

RADII = (1, 2, 3, 5, 10)
REPLICATES = 10_000
SEED = 20261116

CATEGORY = "camera_category"
FIRST = "nearest_annotation_distance_m"
SECOND = "second_distinct_ping_annotation_distance_m"
STATION = "station_id"
ORDER = "bootstrap_order"


def read_ordered_scores(path, *, allow_legacy=False):
    stations = pd.read_csv(path, dtype={STATION: str}, float_precision="round_trip")
    if allow_legacy and {STATION, ORDER}.isdisjoint(stations.columns):
        # The older anonymous input supported only the standalone Table 4 replay.
        stations[STATION] = np.arange(len(stations))
    else:
        if not {STATION, ORDER}.issubset(stations.columns):
            raise ValueError("Keyed scores require station_id and bootstrap_order.")
        if stations[STATION].isna().any() or stations[STATION].str.strip().eq("").any() or not stations[STATION].is_unique:
            raise ValueError("Expected one nonblank, unique station_id per score row.")
        if stations[ORDER].isna().any() or sorted(stations[ORDER]) != list(range(1, len(stations) + 1)):
            raise ValueError("bootstrap_order must index every score row exactly once, starting at 1.")
        stations = stations.sort_values(ORDER).reset_index(drop=True)
    if not (np.isfinite(stations[[FIRST, SECOND]]).all().all()
            and stations[SECOND].ge(stations[FIRST]).all() and stations[FIRST].ge(0).all()):
        raise ValueError("Nearest and second distinct-ping distances must be finite and ordered.")
    return stations


def load_station_scores(path, *, allow_legacy=False):
    stations = read_ordered_scores(path, allow_legacy=allow_legacy)
    if stations[CATEGORY].value_counts().to_dict() != {"none": 28, "uncertain": 12, "present": 9}:
        raise ValueError("Expected the archived 49-station primary cohort (9/12/28).")
    return stations


def load_sensitivity_scores(all_path):
    """Join both frozen tiers to the authoritative released eligibility ledger."""
    all_tier = load_station_scores(all_path)
    precise = read_ordered_scores(all_path.with_name("station_precise_scores.csv"))
    ledger = pd.read_csv(all_path.with_name("Supplementary_Table_1.csv"), dtype=str, keep_default_na=False)
    camera = ledger.loc[
        ledger["method"].eq("Vessel-deployed camera") & ledger["footprint"].isin(("inside", "outside"))
    ].set_index(STATION, verify_integrity=True)
    if len(camera) != 74 or not camera["cube_mask"].isin(("valid", "invalid")).all():
        raise ValueError("Expected the 74 linked camera stations with archived swath and CUBE eligibility.")
    footprint = camera["footprint"].eq("inside")
    cube = camera["cube_mask"].eq("valid")
    if set(all_tier[STATION]) != set(precise[STATION]) or set(all_tier[STATION]) != set(camera.index[footprint | cube]):
        raise ValueError("The two score tiers must cover the frozen union of eligible station IDs.")
    if not footprint.equals(cube) or not camera["inclusive_included"].eq("True").equals(footprint):
        raise ValueError("The archived swath, CUBE and inclusive memberships disagree.")
    categories = camera["vegetation_category"].replace({"none coded": "none"})
    if not all_tier[CATEGORY].eq(all_tier[STATION].map(categories)).all():
        raise ValueError("Score categories disagree with the station inventory.")
    strict = footprint & categories.ne("uncertain")
    if not camera["strict_included"].eq("True").equals(strict) or strict.sum() != 37:
        raise ValueError("The archived strict membership differs from the frozen 37 stations.")
    precise[CATEGORY] = precise[STATION].map(categories)
    both = pd.concat([all_tier.assign(annotation_tier="all"), precise.assign(annotation_tier="precise")],
                     ignore_index=True)
    both["comparable_300khz"] = both[STATION].map(footprint)
    return both, cube


def radius_occurrences(stations):
    return pd.concat([stations.assign(radius_m=r, annotation_presence=stations[FIRST].le(r),
                                     at_least_2_ping_support=stations[SECOND].le(r))
                     for r in RADII], ignore_index=True)


def scores(near, radius, cube=None):
    """Station-level denominators, radius metrics and percentile-bootstrap intervals."""
    aucs, metrics, distributions = [], [], []
    for tier, rows in near.groupby("annotation_tier", sort=False):
        rr = radius.loc[radius.annotation_tier.eq(tier)]
        cohorts = {"primary_swath": rows.comparable_300khz.to_numpy()}
        if cube is not None:
            cohorts["secondary_existing_CUBE"] = rows.station_id.map(cube).to_numpy()
        for cat, cc in rows.loc[rows.comparable_300khz].groupby("camera_category"):
            d = cc.nearest_annotation_distance_m.to_numpy()
            q1, q3 = np.quantile(d, [.25, .75])
            distributions.append(dict(cohort="primary_swath", annotation_tier=tier, camera_category=cat,
                                      N=len(d), median_m=np.median(d), mean_m=d.mean(), Q1_m=q1, Q3_m=q3,
                                      IQR_m=q3-q1, min_m=d.min(), max_m=d.max()))
        for cohort, included in cohorts.items():
            for interpretation in ("strict", "inclusive"):
                eligible = included & (rows.camera_category.ne("uncertain").to_numpy()
                                       if interpretation == "strict" else True)
                y = rows.loc[eligible, "camera_category"].ne("none").to_numpy()
                s = -rows.loc[eligible, "nearest_annotation_distance_m"].to_numpy()
                p, n = s[y], s[~y]
                matrix = (p[:, None] > n).astype(float) + .5 * (p[:, None] == n)
                rng = np.random.default_rng(SEED)
                ip = rng.integers(len(p), size=(REPLICATES, len(p)))
                ine = rng.integers(len(n), size=(REPLICATES, len(n)))
                auc_ci = np.quantile(matrix[ip[:, :, None], ine[:, None, :]].mean(axis=(1, 2)), [.025, .975])
                base = dict(cohort=cohort, annotation_tier=tier, interpretation=interpretation,
                            N=len(y), positive_N=len(p), negative_N=len(n))
                aucs.append(dict(**base, ROC_AUC=matrix.mean(), CI95_low=auc_ci[0], CI95_high=auc_ci[1]))
                ordered = rows.loc[eligible, "station_id"]
                for rad, block in rr.groupby("radius_m", sort=True):
                    block = block.set_index("station_id").loc[ordered]
                    for criterion, col in (("any_annotation", "annotation_presence"),
                                           ("at_least_2_unique_pings", "at_least_2_ping_support")):
                        pred = block[col].to_numpy(dtype=bool)
                        tp, fp = int((y & pred).sum()), int((~y & pred).sum())
                        tn, fn = len(n) - fp, len(p) - tp
                        se, sp = tp / len(p), tn / len(n)
                        se_ci, sp_ci = wilson(tp, len(p)), wilson(tn, len(n))
                        ba_ci = np.quantile(.5 * (pred[y][ip].mean(axis=1) + (~pred[~y])[ine].mean(axis=1)),
                                            [.025, .975])
                        metrics.append(dict(**base, presence_criterion=criterion, radius_m=rad,
                                            TP=tp, FP=fp, FN=fn, TN=tn, sensitivity=se,
                                            specificity=sp, balanced_accuracy=(se + sp) / 2,
                                            sensitivity_Wilson95_low=se_ci[0], sensitivity_Wilson95_high=se_ci[1],
                                            specificity_Wilson95_low=sp_ci[0], specificity_Wilson95_high=sp_ci[1],
                                            balanced_accuracy_bootstrap95_low=ba_ci[0],
                                            balanced_accuracy_bootstrap95_high=ba_ci[1]))
    return pd.DataFrame(aucs), pd.DataFrame(metrics), pd.DataFrame(distributions)


def wilson(k, n):
    z = 1.959963984540054
    p = k / n
    center = (p + z*z/(2*n)) / (1 + z*z/n)
    half = z * np.sqrt(p*(1-p)/n + z*z/(4*n*n)) / (1 + z*z/n)
    return center-half, center+half


def compare(actual, expected, index):
    missing = set(actual.columns) - set(expected.columns)
    if missing:
        raise ValueError(f"Reference table is missing columns: {sorted(missing)}")
    columns = [c for c in actual if c not in index]
    a, b = [d.set_index(index).sort_index()[columns] for d in (actual, expected)]
    pd.testing.assert_frame_equal(a, b, check_dtype=False, rtol=0, atol=1e-8)


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--scores", type=Path, required=True)
    parser.add_argument("--sensitivity", action="store_true",
                        help="Replay both tiers and both eligibility masks using the adjoining candidate CSVs.")
    parser.add_argument("--verify-against", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.sensitivity:
        stations, cube = load_sensitivity_scores(args.scores)
    else:
        stations = load_station_scores(args.scores, allow_legacy=True)
        stations["annotation_tier"] = "all"
        stations["comparable_300khz"] = True
        cube = None
    radius = radius_occurrences(stations)
    outputs = scores(stations, radius, cube)
    metrics = "radius_metrics_all_analyses.csv" if args.sensitivity else "Table_4_Radius_Metrics.csv"
    names = ["roc_auc.csv", metrics, "nearest_distance_summary.csv"]
    keys = [["cohort", "annotation_tier", "interpretation"],
            ["cohort", "annotation_tier", "interpretation", "presence_criterion", "radius_m"],
            ["cohort", "annotation_tier", "camera_category"]]
    if args.verify_against:
        for data, name, key in zip(outputs, names, keys):
            ref = pd.read_csv(args.verify_against / name, float_precision="round_trip")
            if not args.sensitivity:
                ref = ref.query("cohort == 'primary_swath' and annotation_tier == 'all'")
            compare(data, ref, key)
    args.out.mkdir(parents=True, exist_ok=True)
    for data, name in zip(outputs, names):
        data.to_csv(args.out / name, index=False)
    print(f"Recomputed {len(outputs[0])} ROC-AUC rows, {len(outputs[1])} radius rows and "
          f"{len(outputs[2])} distance summaries.")


if __name__ == "__main__":
    main()
