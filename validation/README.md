# Validation workflows

Use Python 3.12. Install the dependencies for these commands with
`python -m pip install -r validation/requirements.txt`. Extract
`technical_validation_data.zip` from Figshare into a directory called `validation_data`.
Run the commands below from the repository root.

## Annotation agreement

```sh
python validation/analyze_annotation_agreement.py \
  --sample validation_data/annotation_reproducibility \
  --out results/agreement
```

Compare `results/agreement/table2_source_data.csv` with the corresponding table in
the Figshare archive. The fixed sample contains 240 reviewed frames. This command
replays matching and bootstrapping on the supplied annotations.

## Field-based spatial corroboration

```sh
python validation/score_station_data.py \
  --scores validation_data/field_corroboration/station_proximity_scores.csv \
  --verify-against validation_data/field_corroboration \
  --out results/field
```

The command checks the two ROC-AUC results, three distance summaries and 20
radius metrics for the primary 49-station cohort. These statistics use the
released distance inputs and preserve the historical bootstrap order. Recreating
the footprint and annotation positions requires the survey inputs and the
georeferencing and calibration described in the article.

## Grayscale conversion

```sh
python validation/convert_to_grayscale.py \
  --dataset-root full_dataset --output-dir grayscale_dataset
```

The converter writes 8-bit grayscale PNGs from rendered JPEGs and copies paired
YOLO labels. It uses the stored pixel axes and retains the source dimensions.
