#!/usr/bin/env python3
"""Convert rendered release JPEGs to grayscale PNGs on the stored pixel grid."""

import argparse
from pathlib import Path
import shutil

import numpy as np
from PIL import Image


FRAME_SIZE = (1920, 1080)


def index_files(directory, suffixes):
    """Index images or labels by their file-ID directory and exact basename."""
    if directory.is_symlink() or not directory.is_dir():
        raise ValueError(f"Expected an extracted directory: {directory}")

    indexed = {}
    portable_keys = set()
    for file_id in sorted(directory.iterdir()):
        if file_id.is_symlink():
            raise ValueError(f"Symlink in dataset tree: {file_id}")
        if not file_id.is_dir():
            continue
        for path in sorted(file_id.iterdir()):
            if path.suffix.lower() not in suffixes:
                continue
            if path.is_symlink() or not path.is_file():
                raise ValueError(f"Expected a regular file: {path}")
            key = (file_id.name, path.stem)
            portable_key = (file_id.name.casefold(), path.stem.casefold())
            if portable_key in portable_keys:
                raise ValueError(f"Duplicate file ID and basename: {path}")
            portable_keys.add(portable_key)
            indexed[key] = path
    return indexed


def convert_image(source, destination):
    # Pillow decodes the stored grid. Do not apply EXIF orientation.
    with Image.open(source) as image:
        if image.format != "JPEG" or image.size != FRAME_SIZE:
            raise ValueError(f"Expected a 1920 x 1080 JPEG: {source}")
        rgb = np.asarray(image.convert("RGB"), dtype=np.uint32)

    # Round the weighted sum of rendered R, G and B half up to an 8-bit value.
    gray = (299 * rgb[:, :, 0] + 587 * rgb[:, :, 1] + 114 * rgb[:, :, 2] + 500) // 1000
    Image.fromarray(gray.astype(np.uint8)).save(destination, format="PNG", compress_level=3)


def convert_dataset(dataset_root, output_dir):
    dataset_root = dataset_root.resolve(strict=True)
    if output_dir.exists() or output_dir.is_symlink():
        raise FileExistsError(f"Output must be a new directory: {output_dir}")
    output_dir = output_dir.resolve()
    if output_dir.is_relative_to(dataset_root):
        raise ValueError("Output must be outside the extracted dataset root.")
    if not output_dir.parent.is_dir():
        raise ValueError(f"Output parent directory does not exist: {output_dir.parent}")

    images = index_files(dataset_root / "images", {".jpg", ".jpeg"})
    labels = index_files(dataset_root / "labels", {".txt"})
    if not images:
        raise ValueError("No JPEGs found under images/<file_id>/.")
    orphan = next(iter(sorted(labels.keys() - images.keys())), None)
    if orphan is not None:
        raise ValueError(f"Label without a matching JPEG: {labels[orphan]}")

    # Exclusive creation keeps existing paths safe even if another run starts.
    output_dir.mkdir()
    try:
        for component in ("images", "labels"):
            (output_dir / component).mkdir()

        for (file_id, basename), source in images.items():
            image_dir = output_dir / "images" / file_id
            image_dir.mkdir(exist_ok=True)
            convert_image(source, image_dir / f"{basename}.png")

            label = labels.get((file_id, basename))
            if label is not None:
                label_dir = output_dir / "labels" / file_id
                label_dir.mkdir(exist_ok=True)
                shutil.copyfile(label, label_dir / label.name)
    except BaseException:
        shutil.rmtree(output_dir)
        raise

    return len(images), len(labels)


def main():
    parser = argparse.ArgumentParser(
        description="Convert rendered RGB JPEGs to 8-bit grayscale PNGs and copy matching YOLO labels."
    )
    parser.add_argument("--dataset-root", required=True, type=Path, help="Directory containing images/ and labels/.")
    parser.add_argument("--output-dir", required=True, type=Path, help="New directory outside the input tree.")
    args = parser.parse_args()
    try:
        image_count, label_count = convert_dataset(args.dataset_root, args.output_dir)
    except (OSError, ValueError) as error:
        parser.exit(1, f"{parser.prog}: {error}\n")

    print(f"Converted {image_count:,} JPEGs and copied {label_count:,} label files. "
          f"Frames without a label file: {image_count - label_count:,}.")


if __name__ == "__main__":
    main()
