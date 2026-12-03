"""Replay the archived substrate assessment from the distribution tables."""

from argparse import ArgumentParser
from pathlib import Path

import numpy as np
import pandas as pd

from score_station_data import (
    CATEGORY as CAMERA, FIRST, RADII, SECOND, STATION, load_station_scores, radius_occurrences,
)

SUBSTRATE = "substrate_category"
CONFIDENCE = "classification_confidence"
ORIGIN = "classification_origin"
DISTANCES = [FIRST, SECOND]
CRITERIA = {
    "any_annotation": "annotation_presence",
    "at_least_2_unique_pings": "at_least_2_ping_support",
}
OBSERVATIONS = {"present": "Present", "uncertain": "Uncertain", "none": "None coded"}
SUBSTRATES = ("Rocky", "Sedimentary", "Mixed", "Uncertain")
SUBSETS = {"A": "Full eligible set", "B": "Rocky", "C": "Rocky + Mixed",
           "D": "High-confidence Rocky + Mixed"}
COMPARISONS = ("strict", "inclusive")
SEED = 20261116
REPLICATES = 10_000
ATOL = 1e-8
COUNT_FIELDS = {"present": "present_n", "uncertain": "uncertain_n", "none": "none_coded_n"}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def keyed(frame, keys, label):
    require(not frame[keys].isna().any().any(), f"{label} contains a missing key.")
    duplicates = frame.loc[frame.duplicated(keys, keep=False), keys].drop_duplicates()
    require(duplicates.empty, f"{label} contains duplicate keys {duplicates.to_dict('records')}.")
    return frame.set_index(keys)


def same_keys(frame, keys, expected, label):
    indexed = keyed(frame, keys, label)
    missing = sorted(expected.difference(indexed.index))
    extra = sorted(indexed.index.difference(expected))
    require(not missing and not extra, f"{label} has missing keys {missing} and extra keys {extra}.")
    return indexed


def equal_tables(actual, reference, keys, label, atol=0.0):
    left = keyed(actual, keys, label).sort_index()
    right = keyed(reference, keys, f"{label} reference").sort_index()
    pd.testing.assert_frame_equal(left, right[left.columns], check_dtype=False,
                                  check_exact=atol == 0, atol=atol, rtol=0, obj=label)


def compare_groups(stations, comparison):
    rows = stations if comparison == "inclusive" else stations.loc[stations[CAMERA].ne("uncertain")]
    return rows, rows[CAMERA].ne("none").to_numpy()


def observation_counts(stations):
    counts = stations[CAMERA].value_counts()
    return {field: int(counts.get(code, 0)) for code, field in COUNT_FIELDS.items()}


def summarize_distances(values):
    d = values.to_numpy()
    if not len(d):
        return dict(N=0, min_m=np.nan, Q1_m=np.nan, median_m=np.nan, Q3_m=np.nan, max_m=np.nan,
                    mean_m=np.nan, IQR_m=np.nan, status="Not estimable (empty group)")
    lo, q1, median, q3, hi = np.quantile(d, [0, .25, .5, .75, 1])
    return dict(N=len(d), min_m=lo, Q1_m=q1, median_m=median, Q3_m=q3, max_m=hi,
                mean_m=d.mean(), IQR_m=q3-q1, status="Estimated")


def score(stations, radius, subset):
    """Use the C12 station bootstrap with its original order, seed and sampling convention."""
    roc, agreement, distributions = [], [], []
    counts = observation_counts(stations)
    for category in OBSERVATIONS:
        values = stations.loc[stations[CAMERA].eq(category), FIRST]
        distributions.append(dict(subset=subset, comparison="observation_categories", group=category,
                                  **summarize_distances(values)))
    radius = radius.set_index(["radius_m", STATION]).sort_index()
    for comparison in COMPARISONS:
        rows, y = compare_groups(stations, comparison)
        n_pos, n_neg = int(y.sum()), int((~y).sum())
        both = n_pos > 0 and n_neg > 0
        empty_groups = " and ".join(group for group, size in (("positive", n_pos), ("negative", n_neg)) if not size)
        status = "Estimated" if both else f"Not estimable (empty {empty_groups} group)"
        included_counts = observation_counts(rows)
        base = dict(subset=subset, interpretation=comparison, cohort_N=len(stations),
                    **counts, excluded_vegetation_uncertain_n=counts["uncertain_n"] -
                    included_counts["uncertain_n"], N=len(y), positive_N=n_pos, negative_N=n_neg)
        auc = ci_lo = ci_hi = np.nan
        if both:
            p, n = -rows.loc[y, FIRST].to_numpy(), -rows.loc[~y, FIRST].to_numpy()
            victories = (p[:, None] > n).astype(float) + .5 * (p[:, None] == n)
            rng = np.random.default_rng(SEED)
            ip = rng.integers(n_pos, size=(REPLICATES, n_pos))
            ine = rng.integers(n_neg, size=(REPLICATES, n_neg))
            auc = victories.mean()
            ci_lo, ci_hi = np.quantile(victories[ip[:, :, None], ine[:, None, :]].mean(axis=(1, 2)),
                                       [.025, .975])
        roc.append(dict(**base, ROC_AUC=auc, CI95_low=ci_lo, CI95_high=ci_hi, status=status))
        positive_label = "present" if comparison == "strict" else "present_or_uncertain"
        for group, mask in ((positive_label, y), ("none", ~y)):
            summary = summarize_distances(rows.loc[mask, FIRST])
            distributions.append(dict(subset=subset, comparison=comparison, group=group, **summary))
        for r in RADII:
            block = radius.loc[r].loc[rows[STATION]]
            for criterion, column in CRITERIA.items():
                pred = block[column].to_numpy(dtype=bool)
                tp, fp = int((y & pred).sum()), int((~y & pred).sum())
                tn, fn = n_neg - fp, n_pos - tp
                se = tp / n_pos if n_pos else np.nan
                sp = tn / n_neg if n_neg else np.nan
                ba_lo = ba_hi = np.nan
                if both:
                    draws = .5 * (pred[y][ip].mean(axis=1) + (~pred[~y])[ine].mean(axis=1))
                    ba_lo, ba_hi = np.quantile(draws, [.025, .975])
                agreement.append(dict(**base, radius_m=r, presence_criterion=criterion, TP=tp, FP=fp,
                                      FN=fn, TN=tn, sensitivity=se, specificity=sp,
                                      balanced_accuracy=(se + sp) / 2,
                                      balanced_accuracy_bootstrap95_low=ba_lo,
                                      balanced_accuracy_bootstrap95_high=ba_hi, status=status))
    return pd.DataFrame(roc), pd.DataFrame(agreement), pd.DataFrame(distributions)


def assemble_analysis(approved, near, radius):
    stations = near[[STATION, CAMERA, "comparable_300khz", "annotation_tier", *DISTANCES]].merge(
        approved[[STATION, SUBSTRATE, CONFIDENCE, ORIGIN]], on=STATION, validate="one_to_one", sort=False)
    require(len(stations) == 49 and stations[STATION].equals(near[STATION])
            and stations[CAMERA].equals(near[CAMERA])
            and stations[DISTANCES].equals(near[DISTANCES]), "Join changed the archived station records.")
    rocky_mixed = stations[SUBSTRATE].isin(["Rocky", "Mixed"])
    masks = {"A": pd.Series(True, index=stations.index), "B": stations[SUBSTRATE].eq("Rocky"),
             "C": rocky_mixed, "D": rocky_mixed & stations[CONFIDENCE].eq("High")}
    subsets = {key: stations.loc[mask] for key, mask in masks.items()}
    counts = pd.crosstab(stations[SUBSTRATE], stations[CAMERA]).reindex(
        index=SUBSTRATES, columns=list(OBSERVATIONS), fill_value=0)
    counts = counts.rename(columns=OBSERVATIONS)
    counts["Total"] = counts.sum(axis=1)
    counts.loc["Total"] = counts.sum(axis=0)
    wide = stations.assign(**{f"in_subset_{key}": mask for key, mask in masks.items()})
    radius_by_station = radius.set_index(["radius_m", STATION])
    for r in RADII:
        ordered = radius_by_station.loc[r].loc[stations[STATION]]
        for field in ["bbox_count", "unique_ping_count", *CRITERIA.values()]:
            wide[f"{field}_{r}m"] = ordered[field].to_numpy()
    roc, agreement, distributions = [pd.concat(results, ignore_index=True) for results in zip(
        *(score(block, radius, key) for key, block in subsets.items()), strict=True)]
    full_auc = roc.loc[roc.subset.eq("A")].set_index("interpretation")["ROC_AUC"]
    roc["delta_from_full_roc_auc"] = roc["ROC_AUC"] - roc["interpretation"].map(full_auc)
    return wide, counts, roc, agreement, distributions, subsets


def load_inputs(fields, substrate):
    near = load_station_scores(fields / "station_proximity_scores.csv").assign(
        comparable_300khz=True, annotation_tier="all")
    expected = keyed(near, [STATION], "keyed station scores").index
    approved = pd.read_csv(substrate / "Substrate_Review_Approved.csv", encoding="utf-8-sig",
                           dtype=str, keep_default_na=False)
    same_keys(approved, [STATION], expected, "approved substrate review")
    require(approved["review_status"].eq("Author approved").all()
            and approved["author_approval_date_kst"].nunique() == 1,
            "The input must be the frozen author-approved substrate inventory.")
    require(approved[SUBSTRATE].isin(SUBSTRATES).all()
            and approved[CONFIDENCE].isin(["High", "Moderate", "Low"]).all(),
            "Unknown substrate category or confidence.")

    # The two archived observed counts are sufficient to recreate the wide output.
    # Distances and occurrence decisions come independently from the keyed score input.
    station_analysis = pd.read_csv(substrate / "Substrate_Station_Analysis.csv", float_precision="round_trip")
    archived = same_keys(station_analysis, [STATION], expected, "archived station counts")
    radius = radius_occurrences(near)
    for name in ("bbox_count", "unique_ping_count"):
        columns = [f"{name}_{r}m" for r in RADII]
        require(archived[columns].notna().all().all() and archived[columns].ge(0).all().all()
                and archived[columns].mod(1).eq(0).all().all(),
                f"{name} must contain nonnegative integer counts.")
        counts = pd.concat([
            archived[f"{name}_{r}m"].rename(name).reset_index().assign(radius_m=r)
            for r in RADII
        ], ignore_index=True)
        radius = radius.merge(counts, on=[STATION, "radius_m"], validate="one_to_one", sort=False)
    require(radius["bbox_count"].ge(1).equals(radius["annotation_presence"])
            and radius["unique_ping_count"].ge(2).equals(radius["at_least_2_ping_support"]),
            "The archived counts disagree with the inclusive distance rules.")
    return approved, near, radius


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--field-data", type=Path, required=True)
    parser.add_argument("--substrate-data", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True, help="New or existing directory outside both inputs")
    args = parser.parse_args()
    approved, near, radius = load_inputs(args.field_data, args.substrate_data)
    wide, counts, roc, agreement, distances, _ = assemble_analysis(approved, near, radius)
    outputs = (
        ("Substrate_Station_Analysis.csv", wide, [STATION], 0.0),
        ("Substrate_Observation_Crosstab.csv", counts.reset_index(), [SUBSTRATE], 0.0),
        ("Substrate_Distance_Summary.csv", distances, ["subset", "comparison", "group"], ATOL),
        ("Substrate_ROC_Summary.csv", roc, ["subset", "interpretation"], ATOL),
        ("Substrate_Radius_Agreement.csv", agreement, ["subset", "interpretation", "radius_m", "presence_criterion"], ATOL),
    )
    destination = args.out.resolve()
    for source in (args.field_data.resolve(), args.substrate_data.resolve()):
        require(destination != source and source not in destination.parents,
                "Choose an output directory outside the distributed inputs.")
    for name, frame, keys, tolerance in outputs:
        reference = pd.read_csv(args.substrate_data / name, float_precision="round_trip")
        require(set(reference) == set(frame), f"{name} columns differ from the reference.")
        equal_tables(frame.rename_axis(columns=None), reference, keys, name, tolerance)
    destination.mkdir(parents=True, exist_ok=True)
    for name, frame, _, _ in outputs:
        frame.to_csv(destination / name, index=False, na_rep="NA", encoding="utf-8-sig")
    print("Reproduced all five archived substrate result tables for 49 stations.")


if __name__ == "__main__":
    main()
