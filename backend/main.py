import json
import logging
import os
import threading
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from fastapi import (
    Depends,
    FastAPI,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from . import (
    account,
    admin_api,
    compliance_api,
    config,
    core,
    dataset_api,
    identity,
    india,
    operations,
    pdf,
    review,
    special,
    storage,
    vision,
    worker,
)
from .models import Analysis, Heartbeat, ImageAsset, uid
from .views import detail, summary

SETTINGS = config.load_settings()


@asynccontextmanager
async def lifespan(app):
    errors = config.validate_settings(SETTINGS)
    if errors and SETTINGS.is_production:
        raise RuntimeError("Invalid production configuration: " + " ".join(errors))
    core.bootstrap()
    stop = threading.Event()
    if SETTINGS.worker_enabled:
        threading.Thread(target=worker.loop, args=(stop,), daemon=True).start()
    yield
    stop.set()


app = FastAPI(title="LabelSure", version="1.0", lifespan=lifespan)


def _allowed_origin(origin: str, host: str | None) -> bool:
    clean = origin.rstrip("/")
    if clean in SETTINGS.allowed_origins:
        return True
    return bool(host and urlsplit(origin).netloc == host)


@app.middleware("http")
async def protection(request: Request, call_next):
    ref = uid()[:12]
    if request.method not in (
        "GET",
        "HEAD",
        "OPTIONS",
    ) and not request.url.path.startswith("/api/v1/"):
        origin = request.headers.get("origin")
        if request.headers.get("x-labelsure") != "1" or (
            origin and not _allowed_origin(origin, request.headers.get("host"))
        ):
            return JSONResponse({"detail": "Reload this page before submitting."}, 403)
    try:
        response = await call_next(request)
    except Exception as exc:
        logging.getLogger(__name__).error(
            "Request failure %s %s", ref, type(exc).__name__
        )
        response = JSONResponse(
            {"detail": f"Could not complete request. Retry with reference {ref}."}, 500
        )
    response.headers.update(
        {
            "X-Trace-Id": ref,
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "DENY",
            "Referrer-Policy": "no-referrer",
        }
    )
    return response


app.include_router(operations.router)
app.include_router(special.router)
app.include_router(account.router)
app.include_router(admin_api.router)
app.include_router(dataset_api.router)
app.include_router(review.router)
app.include_router(india.router)
app.include_router(compliance_api.router)
identity.install(app)

S = Depends(core.db)
U = Depends(core.current)


def operator(user=U):
    core.allow(user, "manufacturer", "inspector")
    return user


operator_session = Depends(operator)


def _pdf_status() -> str:
    try:
        import reportlab  # noqa: F401
    except ImportError:
        return "unavailable"
    font_dir = Path(SETTINGS.noto_font_dir or "/usr/share/fonts/truetype/noto")
    required = (
        "NotoSans-Regular.ttf",
        "NotoSans-Bold.ttf",
        "NotoSansDevanagari-Regular.ttf",
    )
    if not all((font_dir / f).is_file() for f in required):
        return "fonts-missing"
    return "reportlab"


def _health_payload(s: Session) -> tuple[dict, int]:
    try:
        beat = s.get(Heartbeat, "worker")
        db_status = "postgresql" if SETTINGS.uses_postgres else "sqlite"
    except Exception:
        beat = None
        db_status = "unavailable"
    worker_ok = bool(
        beat
        and (
            datetime.now(UTC) - datetime.fromisoformat(beat.updated_at)
        ).total_seconds()
        < 300
    )
    ocr = vision.engine_status()
    payload = {
        "backend": "ok",
        "database": db_status,
        "object_storage": storage.status(),
        "ocr_engine": ocr["engine"] if ocr["status"] == "available" else "unavailable",
        "rule_engine": "demo",
        "pdf_generation": _pdf_status(),
        "worker": "online" if worker_ok else "no recent heartbeat",
    }
    return payload, (503 if db_status == "unavailable" else 200)


@app.get("/health")
def health(s: Session = S):
    payload, code = _health_payload(s)
    return JSONResponse(payload, status_code=code)


@app.get("/api/capabilities")
def capabilities(s: Session = S, user=U):
    active = core.active(s)
    ocr = vision.engine_status()
    lang_names = {"eng": "English", "hin": "Hindi (Devanagari)"}
    return dict(
        version=active.version if active else None,
        reviewed=False,
        scripts=[lang_names[code] for code in ocr["languages"] if code in lang_names],
    )


@app.get("/api/readiness")
def ready(s: Session = S, user=U):
    core.allow(user, "maintainer")
    ocr = vision.engine_status()
    status, _ = _health_payload(s)
    return {
        "items": [
            dict(name=n, status=t, details=d)
            for n, t, d in [
                ("Backend", status["backend"], "FastAPI authoritative API"),
                (
                    "Database",
                    status["database"],
                    "PostgreSQL via SQLAlchemy/Alembic"
                    if SETTINGS.uses_postgres
                    else "Local SQLite development database",
                ),
                ("Worker", status["worker"], "Database queue and OCR"),
                (
                    "OCR engine",
                    f"{ocr['engine']} ({ocr['status']})",
                    "Configured languages: " + ", ".join(ocr["languages"]),
                ),
                (
                    "Rule library",
                    "Demo only",
                    (lambda c: f"{c['source_verified']}/{c['sources_total']} sources verified, {c['rule_families_implemented']} draft families, {c['rules_approved']} approved, {c['rules_active']} active.")(compliance_api.registry_counts(s)),
                ),
                (
                    "Private storage",
                    status["object_storage"],
                    "MinIO" if storage.REMOTE else "Local files",
                ),
                ("PDF generation", status["pdf_generation"], "Snapshot report renderer"),
                ("Product identity", "Sandbox", "Synthetic catalogue only."),
                ("Marketplace", "Sandbox", "No authorised live partner configured."),
                ("Weighing", "Simulator", "Hardware and reviewed tolerance required."),
                ("Nutrition scoring", "Disabled", "Requires a reviewed rubric."),
                (
                    "Public analytics and email",
                    "Disabled",
                    "Disclosure and provider approval required.",
                ),
            ]
        ]
    }


class Context(BaseModel):
    package: (
        Literal["Retail", "Wholesale", "Industrial", "Institutional", "Unknown"] | None
    ) = None
    online: bool | None = None
    category: str = Field(default="Unknown", max_length=100)
    origin: Literal["domestic", "imported", "unknown"] = "unknown"
    jurisdiction: str = Field(default="IN", max_length=50)
    date: str = ""
    exception: str = Field(default="", max_length=300)
    region: str = ""
    notes: str = Field(default="", max_length=1000)


class Intake(BaseModel):
    name: str = Field(default="", max_length=250)
    context: Context = Field(default_factory=Context)


class Submit(BaseModel):
    mode: Literal["demo"]


def save(s, a):
    s.commit()
    return detail(s, a)


@app.post("/api/analyses")
def create(data: Intake, s: Session = S, user=operator_session):
    c = data.context
    if c.region and c.region not in operations.REGIONS:
        raise HTTPException(422, "Select a listed region or leave blank.")
    if c.date:
        try:
            date.fromisoformat(c.date)
        except ValueError:
            raise HTTPException(422, "Use YYYY-MM-DD.") from None
    return save(s, core.new_analysis(s, user, data.name, c.model_dump()))


@app.post("/api/sample")
def sample(s: Session = S, user=operator_session):
    a = core.new_analysis(
        s,
        user,
        "Classic salted potato chips",
        {"category": "Food", "origin": "domestic"},
    )
    for p in ["front", "back"]:
        name = p + ".png"
        core.attach(s, a, (Path("samples") / name).read_bytes(), name, p.title())
    core.submit(s, a)
    return save(s, a)


@app.get("/api/analyses")
def listing(
    q: str = "",
    page: int = Query(1, ge=1),
    limit: int = Query(20, ge=1, le=100),
    review: bool | None = None,
    status: str = "",
    s: Session = S,
    user=operator_session,
):
    query = select(Analysis).where(
        core.scoped(user), Analysis.kind.in_(["standard", "revision"])
    )
    if q:
        query = query.where(
            or_(
                Analysis.name.icontains(q, autoescape=True),
                Analysis.id.contains(q, autoescape=True),
            )
        )
    if status:
        query = query.where(Analysis.status == status)
    if review is not None:
        query = query.where(Analysis.needs_review == review)
    total = s.scalar(select(func.count()).select_from(query.subquery()))
    return dict(
        total=total,
        items=[
            summary(a)
            for a in s.scalars(
                query.order_by(Analysis.created_at.desc())
                .offset((page - 1) * limit)
                .limit(limit)
            )
        ],
    )


@app.get("/api/analyses/{aid}")
def get_analysis(aid: str, s: Session = S, user=U):
    return detail(s, core.accessible(s, user, aid))


def draft(s, user, aid):
    a = core.accessible(s, user, aid, True, True)
    if a.owner_id != user.id or a.status != "draft":
        raise HTTPException(409, "Only your unsubmitted draft can be changed.")
    return a


@app.post("/api/analyses/{aid}/images")
def upload(
    aid: str,
    file: UploadFile = File(),
    panel: str = Form("Other"),
    rotation: int = Form(0),
    crop: str = Form(""),
    s: Session = S,
    user=operator_session,
):
    try:
        area = json.loads(crop) if crop else None
        if area is not None and not isinstance(area, list):
            raise ValueError()
    except ValueError:
        raise HTTPException(422, "Select a valid crop.") from None
    img = core.attach(
        s,
        draft(s, user, aid),
        file.file.read(int(os.getenv("MAX_IMAGE_BYTES", "").strip() or "10485760") + 1),
        file.filename,
        panel,
        rotation,
        area,
    )
    s.commit()
    return core.image_data(img)


@app.delete("/api/analyses/{aid}/images/{iid}")
def remove(aid: str, iid: str, s: Session = S, user=operator_session):
    a = draft(s, user, aid)
    img = s.scalar(select(ImageAsset).filter_by(analysis_id=a.id, id=iid))
    if not img:
        raise HTTPException(404, "Image unavailable.")
    s.delete(img)
    s.commit()
    storage.remove(img.storage_key)
    storage.remove(img.storage_key + ".png")
    return {"removed": True}


@app.get("/api/images/{iid}")
def image(iid: str, s: Session = S, user=U):
    img = s.get(ImageAsset, iid)
    if not img:
        raise HTTPException(404, "Record unavailable.")
    core.accessible(s, user, img.analysis_id)
    return Response(storage.read(img.storage_key + ".png"), media_type="image/png")


@app.post("/api/analyses/{aid}/submit")
def submit(aid: str, data: Submit, s: Session = S, user=operator_session):
    a = core.accessible(s, user, aid, True, True)
    if user.id != a.owner_id:
        raise HTTPException(403, "Only the owner may submit.")
    core.submit(s, a)
    return save(s, a)


@app.post("/api/analyses/{aid}/retry")
def retry(aid: str, s: Session = S, user=U):
    a = core.accessible(s, user, aid, lock=True)
    core.retry(s, a)
    return save(s, a)


@app.post("/api/analyses/{aid}/rescan")
def rescan(aid: str, s: Session = S, user=operator_session):
    parent = core.accessible(s, user, aid, True)
    a = core.new_analysis(
        s, user, parent.name, Context.model_validate(parent.context).model_dump()
    )
    a.parent_id = aid
    return save(s, a)


@app.get("/api/analyses/{aid}/report.{ext}")
def download(aid: str, ext: Literal["json", "pdf"], s: Session = S, user=U):
    a = core.accessible(s, user, aid)
    if not a.snapshot:
        raise HTTPException(409, "Wait for the report to finish.")
    headers = {"Content-Disposition": f'attachment; filename="LabelSure-{a.id}.{ext}"'}
    if ext == "json":
        return JSONResponse(a.snapshot, headers=headers)
    try:
        data = pdf.render(
            a.snapshot,
            lambda iid: storage.read(s.get(ImageAsset, iid).storage_key + ".png"),
        )
    except Exception:
        raise HTTPException(
            503, "PDF export failed. The report is saved. Retry the download."
        ) from None
    return Response(data, media_type="application/pdf", headers=headers)


if Path("frontend/dist/index.html").exists():
    app.mount("/", StaticFiles(directory="frontend/dist", html=True))
