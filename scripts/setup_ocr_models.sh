#!/usr/bin/env bash
set -euo pipefail

# Download and verify official PaddleOCR PP-OCRv4 CPU inference models
# into PADDLE_MODEL_DIR (default: .local/models/paddle).
# License: Apache-2.0 (https://github.com/PaddlePaddle/PaddleOCR)
# Run ahead of time; LabelSure never downloads models during analysis requests.

TARGET_DIR="${1:-${PADDLE_MODEL_DIR:-.local/models/paddle}}"
TMP_DIR="$(mktemp -d)"
cleanup() { rm -rf "$TMP_DIR"; }
trap cleanup EXIT

mkdir -p "$TARGET_DIR/en" "$TARGET_DIR/devanagari"

download_and_verify() {
  local name="$1"
  local url="$2"
  local expected_sha="$3"
  local archive="$TMP_DIR/$name.tar"

  echo "Downloading $name..."
  curl -fSL --retry 3 --retry-delay 2 "$url" -o "$archive"
  local actual_sha
  actual_sha="$(sha256sum "$archive" | awk '{print $1}')"
  if [ "$actual_sha" != "$expected_sha" ]; then
    echo "ERROR: SHA-256 mismatch for $name" >&2
    echo "  expected: $expected_sha" >&2
    echo "  actual:   $actual_sha" >&2
    exit 1
  fi
  echo "Verified $name ($actual_sha)"
  tar -xf "$archive" -C "$TMP_DIR"
}

download_and_verify \
  "ch_PP-OCRv4_det_infer" \
  "https://paddleocr.bj.bcebos.com/PP-OCRv4/chinese/ch_PP-OCRv4_det_infer.tar" \
  "5f7217e0a89612e2f80d62f3c99a8bf5f7ae9cdc1ffd706be7dde07765627edf"

download_and_verify \
  "en_PP-OCRv4_rec_infer" \
  "https://paddleocr.bj.bcebos.com/PP-OCRv4/english/en_PP-OCRv4_rec_infer.tar" \
  "d5ae153a6fbdacd5776543d3194c4258154ed6f83467d55de1cc345f7dd20322"

download_and_verify \
  "devanagari_PP-OCRv4_rec_infer" \
  "https://paddleocr.bj.bcebos.com/PP-OCRv4/multilingual/devanagari_PP-OCRv4_rec_infer.tar" \
  "3dc97c313ef1852abe768a0fba89e38be3f8745e5b0f6a48fb720746426f3576"

download_and_verify \
  "ch_ppocr_mobile_v2.0_cls_infer" \
  "https://paddleocr.bj.bcebos.com/dygraph_v2.0/ch/ch_ppocr_mobile_v2.0_cls_infer.tar" \
  "507352585040d035da3b1e6374694ad679a850acb0a36a8d0d47984176357717"

rm -rf "$TARGET_DIR/det" "$TARGET_DIR/cls" "$TARGET_DIR/en/rec" "$TARGET_DIR/devanagari/rec"
mv "$TMP_DIR/ch_PP-OCRv4_det_infer" "$TARGET_DIR/det"
mv "$TMP_DIR/ch_ppocr_mobile_v2.0_cls_infer" "$TARGET_DIR/cls"
mv "$TMP_DIR/en_PP-OCRv4_rec_infer" "$TARGET_DIR/en/rec"
mv "$TMP_DIR/devanagari_PP-OCRv4_rec_infer" "$TARGET_DIR/devanagari/rec"

# Remove macOS AppleDouble sidecar metadata included in upstream archives.
find "$TARGET_DIR" -name '._*' -delete

cat > "$TARGET_DIR/MODEL_MANIFEST.json" <<'EOF'
{
  "license": "Apache-2.0",
  "source": "https://paddleocr.bj.bcebos.com/",
  "models": {
    "det": {
      "archive": "ch_PP-OCRv4_det_infer.tar",
      "sha256": "5f7217e0a89612e2f80d62f3c99a8bf5f7ae9cdc1ffd706be7dde07765627edf"
    },
    "en/rec": {
      "archive": "en_PP-OCRv4_rec_infer.tar",
      "sha256": "d5ae153a6fbdacd5776543d3194c4258154ed6f83467d55de1cc345f7dd20322"
    },
    "devanagari/rec": {
      "archive": "devanagari_PP-OCRv4_rec_infer.tar",
      "sha256": "3dc97c313ef1852abe768a0fba89e38be3f8745e5b0f6a48fb720746426f3576"
    },
    "cls": {
      "archive": "ch_ppocr_mobile_v2.0_cls_infer.tar",
      "sha256": "507352585040d035da3b1e6374694ad679a850acb0a36a8d0d47984176357717"
    }
  }
}
EOF

echo "PaddleOCR models staged and verified at: $TARGET_DIR"
echo "Set PADDLE_MODEL_DIR=$TARGET_DIR (or mount it read-only at /models/paddle in Docker)."
