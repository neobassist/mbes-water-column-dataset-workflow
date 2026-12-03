# Reproduce the revised figures

Run these commands from the repository root using Python 3.12 in the validation
environment. Install the renderer dependencies with:

```sh
python -m pip install -r validation/requirements.txt -r figures/requirements.txt
```

Matplotlib uses a noninteractive backend. Fig. 6 also uses Poppler's
`pdftoppm` on PATH to export the print TIFF and preview. Font rendering,
rasterization and color-profile metadata can vary by installation. The optional
`--icc` argument accepts an sRGB profile for Fig. 6. The figure uses a generated
sRGB profile when the argument is omitted.

Use the matching candidate Figshare files. Here `figshare_files/` contains
the ZIPs, and `figure_data/` and `validation_data/` are the separate
extraction roots for `figure_source_data.zip` and
`technical_validation_data.zip`. Use a fresh output directory for each figure.

```sh
python figures/generate_fig5.py \
  --source figure_data/annotation_characteristics_and_redundancy \
  --out figure_outputs/fig5

python figures/generate_fig6.py \
  --source figure_data/annotation_reproducibility \
  --sample validation_data/annotation_reproducibility/sample.csv \
  --archives figshare_files \
  --out figure_outputs/fig6

python figures/generate_fig8.py \
  --field-data validation_data/field_corroboration \
  --out figure_outputs/fig8

python figures/generate_fig_r3_1.py \
  --substrate-data validation_data/substrate_sensitivity \
  --out figure_outputs/fig_r3_1
```

| Figure | Authoritative inputs and panels | Expected outputs |
| --- | --- | --- |
| Fig. 5 | Frozen histogram and SSIM-by-ping CSVs. Three box-geometry histograms and archived fan SSIM summaries for assigned-ping differences. | `annotation_characteristics_and_redundancy` PDF, SVG, PNG and TIFF |
| Fig. 6 | Four fixed case rows, archived box edges, crop windows and IoUs, sample manifest and the original JPEG members. The script verifies hashes and reads only the selected R-IDs. | `2026_Sci.Data_Fig06` PDF, SVG, print TIFF and preview PNG |
| Fig. 8 | Primary all-tier station distances and archived ROC-AUC. Nearest-distance points and medians, strict and inclusive ROC curves. | `Figure_8_Optional` PDF, SVG, TIFF and previews, retaining the archived renderer's filename |
| Fig. R3-1 | Frozen station analysis, substrate cross-tabulation and ROC summary. Category counts, two subset station-distance displays, and AUC plus archived intervals. | `Substrate_Sensitivity_Figure` PDF and PNG |

The renderers follow the original source layouts. Production Illustrator
exports and the manuscript's embedded figure files remain separate from these
regenerated outputs. Fig. 6 uses the published-candidate stored JPEG grid and
displays the archived crops. Its execution needs neither the private annotation
experiment directory nor the sample selector.
