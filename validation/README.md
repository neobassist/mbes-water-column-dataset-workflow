# Validation workflows

This local revision candidate reproduces reported results from the supplied
images, labels and derived tables. Obtain the matching approved Figshare
version when available. Precise position, identified station and optical
material in the local data candidate have a separate disclosure review.

Use Python 3.12 and install both requirement files from the repository root.

```sh
python -m pip install -r requirements.txt -r validation/requirements.txt
```

In the commands below, `figshare_files` is a directory with the Figshare
distribution files. Extract `figshare_files/technical_validation_data.zip`
into `validation_data` with a ZIP64-compatible extractor. Run from the
repository root with fresh output directories. The commands use paths relative
to the current directory and accept other paths as CLI arguments.

## Table 1

Count canonical images from the ZIP indexes and validate and count every YOLO
row in the label ZIP. The command compares each recording against the
distribution's `metadata.csv`.

```sh
python -m validation.verify_dataset_counts --archives figshare_files --out results/table1.csv
```

For a separate three-frame preparation smoke test, see the repository README.

## Table 2

```sh
python validation/analyze_annotation_agreement.py \
  --sample validation_data/annotation_reproducibility \
  --out results/agreement
```

Compare the 20 result rows in `results/agreement/table2_source_data.csv`
with the archived table in the input folder. The script replays matching and
bootstrapping on the same 240 reviewed frames. It uses the fixed sample.

## Table 3

```sh
python validation/aggregate_station_inventory.py \
  --inventory validation_data/field_corroboration/Supplementary_Table_1.csv \
  --out results/table3.csv
```

The aggregate reports 78 listed observations, 51 geometrically inside, 25
outside and 2 with unknown membership. The inside count includes two
qualitative diver sites. The camera comparison cohorts have 37 strict and 49
inclusive stations.

## Table 4 and primary ROC-AUC

```sh
python validation/score_station_data.py \
  --scores validation_data/field_corroboration/station_proximity_scores.csv \
  --verify-against validation_data/field_corroboration \
  --out results/field
```

The command checks two ROC-AUCs, three distance summaries and 20 radius
metrics for the primary, all-annotation-tier cohort. `station_id` keys the
records and `bootstrap_order` restores the archived finite sampling order.
Older three-column anonymous inputs remain readable for this standalone
comparison.

## Precise-only and CUBE sensitivity

```sh
python validation/score_station_data.py --sensitivity \
  --scores validation_data/field_corroboration/station_proximity_scores.csv \
  --verify-against validation_data/field_corroboration \
  --out results/sensitivity
```

Siblings `station_precise_scores.csv` and `Supplementary_Table_1.csv`
provide the precise-tier distances and the linked-camera eligibility
fields. The script checks the original observation categories and matches
the 49 eligible station IDs by key for both tiers. The footprint and CUBE
masks agree across the 74 coordinate- and code-linked stations. The 25
excluded records need no distances for this replay. The command checks
eight ROC-AUC, 80 radius and six distance-summary rows. For each tier,
`bootstrap_order` preserves the finite draw sequence even if the CSV rows
are reordered.

## Substrate sensitivity

```sh
python validation/analyze_substrate_sensitivity.py \
  --field-data validation_data/field_corroboration \
  --substrate-data validation_data/substrate_sensitivity \
  --out results/substrate
```

The replay joins archived scores and frozen review calls by station ID.
Two archived count columns per radius in the station analysis table are inputs
to recreating the detailed station table. Threshold flags and all four
aggregate tables are recomputed. The CLI checks all five outputs against the
supplied results before writing, with a zero relative tolerance and absolute
tolerance of `1e-8` for floating-point summaries. The high-confidence Rocky
plus Mixed strict comparison has zero positive sites and its AUC is missing.

## Grayscale conversion

```sh
python validation/convert_to_grayscale.py \
  --dataset-root full_dataset --output-dir grayscale_dataset
```

Here `full_dataset` contains extracted `images/` and `labels/` directories.
The converter writes 8-bit grayscale PNGs on the stored JPEG pixel grid and
copies paired labels byte for byte. The three-frame preparation output also
works as a small input. Conversion reuses rendered RGB intensities.

## Steps that need additional material

- Reconstructing CUBE membership or the sounding footprint from scratch
  requires geospatial source files and project export settings. The staged
  eligibility flags and distances are sufficient for the archived score replay.
- The frame and annotation metadata are distributed as derived products.
  Rebuilding frame/ping matches and geographic centres requires historical
  OCR/QC inputs, Qimera navigation and vessel heading, and the archived
  calibration and conversion inputs.
- The preparation workflow starts from JPG and YOLO files. Raw sonar and
  recorded video acquisition or extraction require the original sources and
  the software documented in the article, including FMMidwater and Qimera
  where applicable. No model training is required.
- See the [figure workflows](../figures/README.md) for Figs. 5, 6, 8 and R3-1.
  Third-party map, original optical and calibration sources remain outside
  these workflows.
