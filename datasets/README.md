# LabelSure OCR Dataset Workspace

This directory stores dataset schemas, manifest templates, and (locally only, gitignored)
authorized product photographs for OCR evaluation and calibration.

## Rules

1. **Do NOT commit private or commercial photographs** into Git. `real/`, `challenging/`,
   `benchmark/`, and `synthetic/` contents (except `.gitkeep`) are gitignored.
2. **Never count generated synthetic labels as real commercial package photographs.**
   Keep `source_type` set accurately to `"synthetic"`, `"challenging"`, or `"real"`.
3. **Group splits by `product_id` and near-duplicate dHash clusters.** Do not let different
   angles or resizes of the same product leak between `dev`, `calibration`, and `test`.
4. **Proposed initial real-world target:** 50 distinct products (~150 package-side photos)
   across `snacks`, `biscuits`, `dairy`, `beverages`, `cosmetics`, `grocery`, `household`,
   and `imported`.

See [DATASET_GUIDE.md](../docs/DATASET_GUIDE.md) and [`backend/dataset.py`](../backend/dataset.py).
