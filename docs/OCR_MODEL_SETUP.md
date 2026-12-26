# PaddleOCR Offline Model Setup & Licensing (Phase 4)

LabelSure **never** downloads OCR models during an analysis request. All PaddleOCR model
weights must be staged ahead of time in a persistent directory and excluded from Git.

## Verified Runtime Package Versions (Python 3.12, Linux x86_64)

Installed in isolated `.venv-paddle/` from [`requirements-paddle.txt`](../requirements-paddle.txt):

| Package | Version | Note |
|---|---|---|
| `setuptools` | `<82` (pinned `>=69,<82`) | Required on Python 3.12 because `paddle.utils.cpp_extension` imports `setuptools` |
| `numpy` | `1.26.4` (`>=1.26,<2`) | Compatible with PaddlePaddle 2.6.2 & OpenCV 4.11 |
| `opencv-python` | `4.11.0` | Pulled transitively by `paddleocr==2.10.0` |
| `protobuf` | `7.37.1` | Runtime-verified with PP-OCRv4 CPU inference |
| `paddlepaddle` | `2.6.2` | CPU-only build |
| `paddleocr` | `2.10.0` | Uses PP-OCRv4 inference API (`use_angle_cls=True`, `show_log=False`) |

## Official Model Assets (Apache-2.0 License)

Downloaded from official PaddleOCR distribution (`https://paddleocr.bj.bcebos.com/`), License: **Apache-2.0** (`https://github.com/PaddlePaddle/PaddleOCR`):

| Role | Target Subdir | Archive | Verified SHA-256 |
|---|---|---|---|
| Detection (multilingual) | `det/` | `ch_PP-OCRv4_det_infer.tar` | `5f7217e0a89612e2f80d62f3c99a8bf5f7ae9cdc1ffd706be7dde07765627edf` |
| Recognition (English/Latin) | `en/rec/` | `en_PP-OCRv4_rec_infer.tar` | `d5ae153a6fbdacd5776543d3194c4258154ed6f83467d55de1cc345f7dd20322` |
| Recognition (Devanagari/Hindi) | `devanagari/rec/` | `devanagari_PP-OCRv4_rec_infer.tar` | `3dc97c313ef1852abe768a0fba89e38be3f8745e5b0f6a48fb720746426f3576` |
| Text Angle Classifier | `cls/` | `ch_ppocr_mobile_v2.0_cls_infer.tar` | `507352585040d035da3b1e6374694ad679a850acb0a36a8d0d47984176357717` |

## Automated Staging Scripts

Linux / macOS:
```bash
bash scripts/setup_ocr_models.sh .local/models/paddle
```

Windows (PowerShell):
```powershell
.\scripts\setup_ocr_models.ps1 -TargetDir .local\models\paddle
```

Both scripts verify SHA-256 checksums, strip macOS `._*` AppleDouble sidecar files included
inside upstream tarballs, and leave a `MODEL_MANIFEST.json` record.

## Environment Variables

```dotenv
INSTALL_PADDLE=1                 # Build-time Docker arg (keep 0 for slim default builds)
OCR_ENGINE=hybrid                # tesseract (default) | paddle | hybrid
OCR_HYBRID_PRIMARY=tesseract     # tesseract | paddle
PADDLE_MODEL_DIR=/models/paddle  # Shared root containing det/, cls/, en/rec/, devanagari/rec/
PADDLE_EN_MODEL_DIR=             # Optional override for English recognition root
PADDLE_DEV_MODEL_DIR=            # Optional override for Devanagari recognition root
PADDLE_CPU_THREADS=2             # CPU threads per PaddleOCR model instance
```

Legacy flat `PADDLE_MODEL_DIR/{det,rec,cls}` layout remains supported for backward compatibility.

## Docker Volume Note

Mount the staged directory read-only into both `web` and `worker` containers when enabling
`OCR_ENGINE=paddle` or `OCR_ENGINE=hybrid`:

```yaml
volumes:
  - ./.local/models/paddle:/models/paddle:ro
```

Do not bake model weights or commit `*.pdmodel` / `*.pdiparams` into Git (ignored via `.gitignore`).
