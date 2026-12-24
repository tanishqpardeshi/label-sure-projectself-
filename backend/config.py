"""Centralized runtime configuration and fail-closed validation (no secret logging)."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def _bool_env(name: str, default: bool) -> bool:
    raw = os.getenv(name)
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _int_env(names: tuple[str, ...], default: int) -> int:
    for name in names:
        raw = os.getenv(name)
        if raw is not None and raw.strip() != "":
            return int(raw.strip())
    return default


@dataclass(frozen=True)
class Settings:
    app_env: str
    demo_enabled: bool
    cookie_secure: bool
    worker_enabled: bool
    data_dir: Path
    database_url: str
    minio_endpoint: str
    minio_bucket: str
    minio_secure: bool
    minio_access_key: str
    minio_secret_key: str
    session_secret: str
    allowed_origins: tuple[str, ...]
    ocr_engine: str
    ocr_languages: tuple[str, ...]
    paddle_model_dir: str
    paddle_en_model_dir: str
    paddle_dev_model_dir: str
    ocr_hybrid_primary: str
    noto_font_dir: str
    max_images: int
    max_image_bytes: int
    max_pixels: int
    region_min_count: int
    gemini_configured: bool

    @property
    def is_production(self) -> bool:
        return self.app_env == "production"

    @property
    def uses_postgres(self) -> bool:
        return self.database_url.startswith(("postgresql://", "postgresql+psycopg://"))

    @property
    def uses_minio(self) -> bool:
        return bool(self.minio_endpoint)


def load_settings() -> Settings:
    data_raw = os.getenv("LABELSURE_DATA", "").strip()
    data_dir = Path(data_raw or ".local").resolve()
    app_env = (
        os.getenv("APP_ENV", "").strip()
        or os.getenv("NODE_ENV", "").strip()
        or "development"
    ).lower()
    demo_enabled = os.getenv("LABELSURE_DEMO", "").strip() == "1"
    cookie_secure = _bool_env("COOKIE_SECURE", not demo_enabled)

    raw_origins = (
        os.getenv("ALLOWED_ORIGINS", "").strip()
        or os.getenv("APP_ORIGIN", "").strip()
    )
    allowed_origins = tuple(
        origin.strip().rstrip("/") for origin in raw_origins.split(",") if origin.strip()
    )

    minio_secure_raw = os.getenv("MINIO_SECURE", "").strip()
    if not minio_secure_raw:
        minio_secure = _bool_env("MINIO_TLS", True)
    else:
        minio_secure = _bool_env("MINIO_SECURE", True)

    ocr_languages_raw = os.getenv("OCR_LANGUAGES", "").strip() or "eng+hin"
    ocr_languages = tuple(
        lang.strip().lower()
        for lang in ocr_languages_raw.replace(",", "+").split("+")
        if lang.strip()
    ) or ("eng", "hin")

    max_upload_mb = os.getenv("MAX_UPLOAD_MB", "").strip()
    default_max_bytes = (
        int(float(max_upload_mb) * 1024 * 1024) if max_upload_mb else 10485760
    )

    worker_raw = os.getenv("LABELSURE_WORKER", "").strip()
    database_url = (
        os.getenv("DATABASE_URL", "").strip() or f"sqlite:///{data_dir}/labelsure.sqlite"
    )

    return Settings(
        app_env=app_env,
        demo_enabled=demo_enabled,
        cookie_secure=cookie_secure,
        worker_enabled=(worker_raw or "1") == "1",
        data_dir=data_dir,
        database_url=database_url,
        minio_endpoint=os.getenv("MINIO_ENDPOINT", "").strip(),
        minio_bucket=os.getenv("MINIO_BUCKET", "").strip() or "labelsure",
        minio_secure=minio_secure,
        minio_access_key=os.getenv("MINIO_ACCESS_KEY", "").strip(),
        minio_secret_key=os.getenv("MINIO_SECRET_KEY", "").strip(),
        session_secret=os.getenv("SESSION_SECRET", ""),
        allowed_origins=allowed_origins,
        ocr_engine=os.getenv("OCR_ENGINE", "").strip().lower() or "tesseract",
        ocr_languages=ocr_languages,
        paddle_model_dir=os.getenv("PADDLE_MODEL_DIR", "").strip(),
        paddle_en_model_dir=os.getenv("PADDLE_EN_MODEL_DIR", "").strip(),
        paddle_dev_model_dir=os.getenv("PADDLE_DEV_MODEL_DIR", "").strip(),
        ocr_hybrid_primary=os.getenv("OCR_HYBRID_PRIMARY", "tesseract").strip().lower() or "tesseract",
        noto_font_dir=os.getenv("NOTO_FONT_DIR", "").strip(),
        max_images=_int_env(("MAX_IMAGES_PER_ANALYSIS", "MAX_IMAGES"), 6),
        max_image_bytes=_int_env(("MAX_IMAGE_BYTES",), default_max_bytes),
        max_pixels=_int_env(("MAX_PIXELS",), 25000000),
        region_min_count=max(3, _int_env(("REGION_MIN_COUNT",), 5)),
        # GEMINI_API_KEY is strictly optional and not required for OCR, rules, PDF, or auth.
        gemini_configured=bool(os.getenv("GEMINI_API_KEY", "").strip()),
    )


def validate_settings(cfg: Settings) -> list[str]:
    """Return human-readable validation errors without revealing secret values."""
    errors: list[str] = []
    if cfg.ocr_engine not in ("paddle", "tesseract", "hybrid"):
        errors.append("OCR_ENGINE must be 'paddle', 'tesseract', or 'hybrid'.")
    if cfg.ocr_hybrid_primary not in ("paddle", "tesseract"):
        errors.append("OCR_HYBRID_PRIMARY must be 'paddle' or 'tesseract'.")
    if cfg.max_images < 1 or cfg.max_images > 20:
        errors.append("MAX_IMAGES / MAX_IMAGES_PER_ANALYSIS must be between 1 and 20.")
    if cfg.max_image_bytes < 1024:
        errors.append("MAX_IMAGE_BYTES / MAX_UPLOAD_MB is too small.")
    if cfg.uses_minio:
        if "://" in cfg.minio_endpoint:
            errors.append(
                "MINIO_ENDPOINT must be host:port without http:// or https:// scheme (use MINIO_SECURE)."
            )
        if not cfg.minio_access_key or not cfg.minio_secret_key:
            errors.append(
                "MINIO_ENDPOINT requires both MINIO_ACCESS_KEY and MINIO_SECRET_KEY."
            )
    if cfg.is_production:
        if cfg.demo_enabled:
            errors.append("LABELSURE_DEMO must be disabled (0) when APP_ENV=production.")
        if not cfg.cookie_secure:
            errors.append("COOKIE_SECURE must be true when APP_ENV=production.")
        if not cfg.uses_postgres:
            errors.append("DATABASE_URL must point to PostgreSQL when APP_ENV=production.")
        if not cfg.uses_minio:
            errors.append("MINIO_ENDPOINT must be configured when APP_ENV=production.")
        if len(cfg.session_secret) < 32:
            errors.append("SESSION_SECRET must be at least 32 characters when APP_ENV=production.")
        if not cfg.allowed_origins or not all(o.startswith("https://") for o in cfg.allowed_origins):
            errors.append("ALLOWED_ORIGINS / APP_ORIGIN must list HTTPS origin(s) in production.")
    return errors


def safe_summary(cfg: Settings) -> dict:
    """Non-sensitive configuration summary safe for logs and diagnostics."""
    return {
        "app_env": cfg.app_env,
        "demo_enabled": cfg.demo_enabled,
        "cookie_secure": cfg.cookie_secure,
        "worker_enabled": cfg.worker_enabled,
        "database_backend": "postgresql" if cfg.uses_postgres else "sqlite",
        "object_storage_backend": "minio" if cfg.uses_minio else "local",
        "minio_bucket": cfg.minio_bucket if cfg.uses_minio else "",
        "minio_secure": cfg.minio_secure if cfg.uses_minio else None,
        "minio_credentials_set": bool(cfg.minio_access_key and cfg.minio_secret_key),
        "session_secret_length_ok": len(cfg.session_secret) >= 32,
        "allowed_origins_count": len(cfg.allowed_origins),
        "ocr_engine": cfg.ocr_engine,
        "ocr_hybrid_primary": cfg.ocr_hybrid_primary,
        "ocr_languages": list(cfg.ocr_languages),
        "paddle_model_dir_set": bool(cfg.paddle_model_dir or cfg.paddle_en_model_dir or cfg.paddle_dev_model_dir),
        "max_images": cfg.max_images,
        "max_image_bytes": cfg.max_image_bytes,
        "max_pixels": cfg.max_pixels,
        "region_min_count": cfg.region_min_count,
        "gemini_configured": cfg.gemini_configured,
    }
