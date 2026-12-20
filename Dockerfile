FROM node:24-bookworm-slim AS ui
WORKDIR /app/frontend
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 LABELSURE_DATA=/data
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    tesseract-ocr fonts-noto-core libstdc++6 ca-certificates \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --create-home labelsure \
    && install -d -o labelsure -g labelsure -m 0700 /data
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
RUN --mount=type=bind,target=/source --mount=type=bind,from=ui,source=/app/frontend/dist,target=/built \
    cp -R /source/backend /source/migrations /source/samples /source/alembic.ini . \
    && mkdir -p frontend/dist && cp -R /built/. frontend/dist/ \
    && chown -R labelsure:labelsure /app
USER labelsure
EXPOSE 3000
CMD ["sh", "-ec", "python -m backend.admin init && exec uvicorn backend.main:app --host 0.0.0.0 --port 3000 --no-access-log"]
