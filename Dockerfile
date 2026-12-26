FROM node:24-bookworm-slim AS ui
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
ARG INSTALL_PADDLE=0
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LABELSURE_DATA=/data OCR_ENGINE=tesseract OCR_LANGUAGES=eng+hin
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr fonts-noto-core libstdc++6 libgomp1 libglib2.0-0 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home labelsure \
    && install -d -o labelsure -g labelsure -m 0700 /data
COPY requirements.txt requirements-paddle.txt ./
RUN pip install --no-cache-dir -r requirements.txt \
    && if [ "$INSTALL_PADDLE" = "1" ]; then pip install --no-cache-dir -r requirements-paddle.txt; fi
RUN --mount=type=bind,target=/source --mount=type=bind,from=ui,source=/app/frontend/dist,target=/built \
    cp -R /source/backend /source/migrations /source/samples /source/alembic.ini . \
    && mkdir -p frontend/dist docs && cp -R /built/. frontend/dist/ \
    && cp /source/docs/LEGAL_REVIEW.csv docs/LEGAL_REVIEW.csv \
    && chown -R labelsure:labelsure /app
USER labelsure
EXPOSE 3000
CMD ["sh", "-ec", "python -m backend.admin init && exec uvicorn backend.main:app --host 0.0.0.0 --port 3000 --no-access-log"]

FROM runtime AS test
USER root
RUN --mount=type=bind,target=/source \
    mkdir -p datasets/manifests datasets/annotations benchmarks \
    && cp -R /source/tests /source/pyproject.toml /source/benchmark.py . \
    && cp /source/benchmarks/score_synthetic_v1.py /source/benchmarks/metrology.py /source/benchmarks/metrology_metrics.py /source/benchmarks/dataset_cleaning.py benchmarks/ \
    && cp /source/datasets/manifests/manifest.template.json /source/datasets/manifests/real_collection_template.json datasets/manifests/ \
    && cp /source/datasets/annotations/annotation.schema.json /source/datasets/annotations/ocr_ground_truth.schema.json datasets/annotations/ \
    && chown -R labelsure:labelsure /app/tests /app/benchmarks /app/datasets /app/pyproject.toml /app/benchmark.py
USER labelsure

FROM runtime AS production
