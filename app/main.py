"""FormulaBase application entry point.

Run:  uvicorn app.main:app --reload
Serves the JSON API under /api and the single-page web UI from /.
On startup it ensures the schema exists and, if the database is empty, loads the
bundled demo dataset so the app is usable immediately.
"""
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

from app.database import init_db, engine
from app.api import router as api_router
from app.models import Formula

WEB_DIR = Path(__file__).resolve().parent.parent / "web"

app = FastAPI(title="FormulaBase", version="1.0", description="Formulation knowledge base & explainable recommender")
app.add_middleware(GZipMiddleware, minimum_size=2048)
app.include_router(api_router)


def _bootstrap():
    """Create tables (and demo-seed if empty). Idempotent and safe to call twice."""
    init_db()
    with Session(engine) as session:
        has_data = session.exec(select(Formula)).first() is not None
    if not has_data:
        try:
            from app.seed import seed
            seed(reset=False)
        except Exception as exc:  # noqa: BLE001
            print(f"[bootstrap] demo seed skipped: {exc}")


# Run once at import time. Some serverless platforms (e.g. Vercel) do not fire ASGI
# lifespan/startup events, which would leave the database without tables and 500 on
# the first request. Doing it here guarantees the schema exists regardless.
try:
    _bootstrap()
except Exception as exc:  # noqa: BLE001
    print(f"[bootstrap] init failed: {exc}")


@app.on_event("startup")
def on_startup():
    # Also run on normal ASGI startup (local uvicorn, most hosts). Idempotent.
    try:
        _bootstrap()
    except Exception as exc:  # noqa: BLE001
        print(f"[startup] init failed: {exc}")


@app.get("/healthz")
def healthz():
    return {"status": "ok"}


# Serve the static single-page UI at the root. Mounted last so /api and /healthz win.
app.mount("/", StaticFiles(directory=str(WEB_DIR), html=True), name="web")
