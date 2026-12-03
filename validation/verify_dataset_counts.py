"""Verify Table 1 recording counts directly from canonical image and label ZIPs."""
from argparse import ArgumentParser
from collections import Counter
import csv
from pathlib import Path
import re
from zipfile import ZipFile

from prepare_dataset import validate_label_rows


def members(archive, root, extension):
    pattern = re.compile(rf"{root}/([0-9]{{4}})/([^/]+)\.{extension}")
    for item in archive.infolist():
        if item.is_dir():
            continue
        entry = pattern.fullmatch(item.filename)
        if entry is None:
            raise ValueError(f"Unexpected archive path: {item.filename}")
        yield entry.groups(), item


def count_archives(folder):
    images, labels = set(), set()
    for i in range(1, 4):
        with ZipFile(folder / f"images_part{i:02d}.zip") as archive:
            for key, item in members(archive, "images", "jpg"):
                if key in images:
                    raise ValueError(f"Duplicate image: {item.filename}")
                images.add(key)
    boxes = Counter()
    with ZipFile(folder / "labels.zip") as archive:
        for key, item in members(archive, "labels", "txt"):
            if key in labels or key not in images:
                raise ValueError(f"Duplicate or unpaired label: {item.filename}")
            count = validate_label_rows(archive.read(item).decode("utf-8").splitlines(), item.filename)
            if not count:
                raise ValueError(f"Canonical label file has no boxes: {item.filename}")
            labels.add(key)
            boxes[key[0]] += count
    image_counts = Counter(file_id for file_id, _ in images)
    label_counts = Counter(file_id for file_id, _ in labels)
    return [(key, image_counts[key], label_counts[key], boxes[key]) for key in sorted(image_counts)]


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--archives", type=Path, required=True, help="Folder containing the four dataset ZIPs and metadata.csv")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = count_archives(args.archives)
    fields = ("line_id", "total_frames", "annotated_frames", "total_bboxes")
    with (args.archives / "metadata.csv").open(encoding="utf-8-sig", newline="") as stream:
        expected = [(row["line_id"], *(int(row[name]) for name in fields[1:]))
                    for row in csv.DictReader(stream)]
    if rows != sorted(expected):
        raise ValueError("Recorded CSV counts differ from the image and label archives.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow((*fields, "unlabelled_frames"))
        writer.writerows((*row, row[1] - row[2]) for row in rows)
    print("Table 1 matches metadata.csv for every recording.")


if __name__ == "__main__":
    main()
