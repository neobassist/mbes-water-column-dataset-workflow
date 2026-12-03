"""Recreate the Table 3 count table from the Supplementary Table 1 ledger."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path

HEADERS = ("Observation / category", "Listed", "Inside", "Outside", "Unknown", "Strict", "Inclusive")
CAMERA = "Vessel-deployed camera"
GROUPS = {
    (CAMERA, "present"): "Camera, present",
    (CAMERA, "uncertain"): "Camera, uncertain",
    (CAMERA, "none coded"): "Camera, none coded",
    (CAMERA, "unavailable"): "Camera, unmatched",
    ("Diver imagery", "Vegetation visible"): "Diver imagery",
    ("Diver imagery", "No conspicuous vegetation in the illustrated view"): "Diver imagery",
}


def aggregate(records):
    stations = set()
    counts = {group: Counter() for group in GROUPS.values()}
    for row in records:
        station = row["station_id"]
        if not station or station in stations:
            raise ValueError(f"Missing or duplicate station ID: {station!r}")
        stations.add(station)
        category = GROUPS[row["method"], row["vegetation_category"]]
        block = counts[category]
        block["Listed"] += 1
        block[{"inside": "Inside", "outside": "Outside", "unavailable": "Unknown"}[row["footprint"]]] += 1
        for label, field in (("Strict", "strict_included"), ("Inclusive", "inclusive_included")):
            block[label] += {"True": 1, "False": 0}[row[field]]
    rows = [(group, *(counts[group][name] for name in HEADERS[1:])) for group in counts]
    return [*rows, ("Total", *(sum(row[i] for row in rows) for i in range(1, len(HEADERS))))]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    with args.inventory.open(encoding="utf-8-sig", newline="") as stream:
        rows = aggregate(csv.DictReader(stream))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADERS)
        writer.writerows(rows)
    print(f"Aggregated Table 3 for {rows[-1][1]} inventory entries.")


if __name__ == "__main__":
    main()
