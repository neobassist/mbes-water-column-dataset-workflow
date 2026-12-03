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
comparison. The other AUC rows in the archive are preserved reference results.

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

- Replaying precise-only or secondary CUBE results requires archived nearest
  and second-distinct-recording-ping distances by station and tier, the
  footprint/CUBE membership flags, camera codes and the original bootstrap
  order. The packaged score input contains the primary eligible set and the
  all-annotation tier. Reconstructing CUBE membership or the sounding footprint
  requires geospatial source files and project export settings.
- The frame and annotation metadata are distributed as derived products.
  Rebuilding frame/ping matches and geographic centres requires historical
  OCR/QC inputs, Qimera navigation and vessel heading, and the archived
  calibration and conversion inputs.
- The preparation workflow starts from JPG and YOLO files. Raw sonar and
  recorded video acquisition or extraction require the original sources and
  the software documented in the article, including FMMidwater and Qimera
  where applicable. No model training is required.
- The Fig. 5 and Fig. 6 source tables support independent redraws. Figure
  rendering scripts and original third-party map, optical and calibration
  sources are outside this workflow. The substrate script reproduces the
  archived tables.
