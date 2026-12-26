# Real-World OCR Dataset Guide (Phase 4)

## Directory Layout

```text
datasets/
├── README.md
├── manifests/
│   └── manifest.template.json     # Tracked sanitized template; *.local.json gitignored
├── annotations/
│   └── annotation.schema.json     # Draft 2020-12 JSON schema; *.local.json gitignored
├── synthetic/                     # Gitignored generated test assets
├── real/                          # Gitignored authorized commercial photos
├── challenging/                   # Gitignored glare, blur, curved, torn, low-light photos
└── benchmark/                     # Gitignored frozen evaluation snapshots
```

Only `README.md`, templates, schema, and `.gitkeep` placeholders are tracked in Git.

## Proposed Initial Benchmark Target

- **Target:** `50` distinct real commercial products (`~150` package-side photographs)
- **Current real commercial photos present:** `0` (`meets_initial_target: false`)
- **Categories:** `snacks`, `biscuits`, `dairy`, `beverages`, `cosmetics`, `grocery`, `household`, `imported`
- **Sides:** `Front`, `Back`, `Left`, `Right`, `Top`, `Bottom`, `Side`, `Other`
- **Quality labels:** `clean`, `blurry`, `glare`, `low_light`, `rotated`, `skewed`, `partial`, `low_res`
- **Source types:** `"real"` (never mix synthetic cards into `"real"` counts!), `"synthetic"`, `"challenging"`

## Split & Leakage Rules (`backend/dataset.py`)

- `validate_entry(entry)` verifies required keys, enums, language list, and normalized `[x, y, w, h]` evidence boxes.
- `assign_product_splits(entries, dev=0.5, calibration=0.2, test=0.3, seed=42, near_dup_distance=6)` uses union-find over **both `product_id` and 64-bit dHash proximity** so multiple angles or resizes of the same pack never leak across splits.
- `check_leakage(entries)` asserts zero `product_id` overlap and zero near-duplicate overlap between `dev`, `calibration`, and `test`.
- `summarize_dataset(entries)` reports real vs synthetic counts separately against the 50/150 target.

## Running Against a Real Local Manifest

```bash
.venv/bin/python benchmarks/ocr_benchmark.py \
  --engines tesseract_baseline,tesseract_improved \
  --manifest datasets/manifests/my_real.local.json \
  --out .local/benchmarks/real_run
```

## Privacy & Authorization

- Use only authorized photographs collected by the project team.
- Do not download unauthorized scraped product images.
- Keep consumer complaint images and commercial photos out of Git and public artifacts.
