# Dataset Licence & Usage Permission Matrix

Audited **2026-12-26**. Never assume a permissive code/card licence grants rights over underlying third-party product photographs. Legal compliance approval remains separate from dataset licences (`0/45` regulatory rules approved).

| Source | Data / DB Licence | Content Licence | Image Licence | Model Training | Commercial Use | Redistribution | ShareAlike Obligation | Attribution Required | Third-Party Rights Caveat | LabelSure Gate Status |
|---|---|---|---|---|---|---|---|---|---|---|
| **PackSense India** (`PackSense/packsense-india`) | `ODbL-1.0` | `DbCL-1.0` | None included | Yes (metadata only) | Yes under ODbL terms | Derived DB must be ODbL-1.0 | **Yes (DB)**; Produced Work exempt | **Yes** (OFF + ODbL) | Community-entered facts; unverified against packs | `PERMITTED_WITH_ATTRIBUTION` |
| **Open Food Facts Images** (AWS Open Data S3) | `ODbL-1.0` | `DbCL-1.0` | `CC-BY-SA-3.0` | Yes (with attribution) | Yes under CC-BY-SA-3.0 | Adapted images must be CC-BY-SA-3.0 | **Yes (adapted images)** | **Yes** (OFF contributors + product URL) | Packaging photos may depict trademarks/logos | `PERMITTED_WITH_ATTRIBUTION` |
| **OFF Nutrition Table Detection** (HF) | `CC-BY-SA-3.0` | `CC-BY-SA-3.0` | `CC-BY-SA-3.0` | Yes (with attribution) | Yes under CC-BY-SA-3.0 | Adapted images/annotations CC-BY-SA-3.0 | **Yes** | **Yes** (OFF) | Same provenance as OFF images (not independent) | `PERMITTED_WITH_ATTRIBUTION` (deferred: 1.22 GiB) |
| **LegalMetrologyDataset** (`arnavgrao/LegalMetrologyDataset`) | MIT (repo card only) | Unclear | **`UNRESOLVED_IMAGE_RIGHTS`** | **Blocked** pending rights review | **Blocked** | **Blocked** | N/A | N/A | `608` Flipkart-style + `186` camera/WhatsApp photos; no verified release/permission | `BLOCKED_UNRESOLVED_RIGHTS` (local `audit_only`) |
| **Food Packaging OCR Dataset** (Mendeley v2, `10.17632/3cpx2fmn3r.2`) | `CC-BY-4.0` | `CC-BY-4.0` | `CC-BY-4.0` (with caveat) | Yes (after checking 3rd-party marks) | Yes under CC-BY-4.0 | Yes with credit & change notice | No | **Yes** (Chia Zi Qi, Multimedia Univ., DOI) | Mendeley licence text explicitly warns further permission may be required for third-party content | `PERMITTED_WITH_ATTRIBUTION` (deferred: 2.39 GiB zip) |
| **ExpDate** (KIST, Seker & Ahn 2022) | `CC-BY-4.0` | `CC-BY-4.0` | `CC-BY-4.0` | Yes | Yes (explicitly stated on dataset page) | Yes with credit & change notice | No | **Yes** (KIST + paper citation) | Packaging logos visible incidentally | `PERMITTED_WITH_ATTRIBUTION` (deferred: Drive folder) |
| **Keetly Core 65** (`keetly_core_65.csv` + own photos) | `CC0-1.0` | `CC0-1.0` | `CC0-1.0` | Yes | Yes | Yes | No | Not required (appreciated) | Author-photographed US grocery items | `PERMITTED_CC0` (US non-India) |
| **Keetly Full 200** (135 OFF-derived rows) | `ODbL-1.0` | `DbCL-1.0` | `CC-BY-SA-3.0` | Yes (with attribution) | Yes under ODbL/CC-BY-SA-3.0 | Derived DB ODbL; adapted images CC-BY-SA-3.0 | **Yes** | **Yes** (OFF + ODbL + CC-BY-SA-3.0) | Shares `openfoodfacts_ecosystem` provenance | `PERMITTED_WITH_ATTRIBUTION` (not independent) |

## Enforcement in Code

`benchmarks/open_acquisition.py` enforces [`check_license_allowed`](file:///home/antigravity/tanishqpardeshi/label-sure-projectself-/benchmarks/open_acquisition.py) before every listing or download call:
- Allowlisted licences: `ODbL-1.0`, `DbCL-1.0`, `CC-BY-SA-3.0`, `CC-BY-4.0`, `CC0-1.0`.
- `hf_legal_metrology` raises `LicenseRejectedError` unless `audit_only=True`.
- Unknown source IDs raise `LicenseRejectedError`.
- Raw images, CSVs, and downloaded manifests are strictly gitignored under `.local/open_datasets/`.
