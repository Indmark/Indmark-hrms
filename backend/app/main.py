"""
VetanAI HRMS API (FastAPI) for Indmark Group.

Run from the backend folder:  uvicorn app.main:app --reload --port 8000
On Vercel the same app runs as a serverless function (see api/index.py at the repository root).
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse

from app.api.routes import (
    attendance, auth, company, documents, employees, leave_expenses, onboarding, organization, payroll, recruitment,
    tax_insurance,
)
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.utils import now_iso
from app.db import persistence
from app.db.migrations import apply_migrations
from app.core.errors import ApiError
from app.services.uploads import LOGOS, POLICIES, stored_path

PERIODIC_SYNC_SECONDS = 15
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


async def _periodic_sync() -> None:
    while True:
        await asyncio.sleep(PERIODIC_SYNC_SECONDS)
        await persistence.sync_now()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await persistence.ensure_ready(apply_migrations)
    # A serverless instance is frozen between requests, so it saves before each reply instead.
    task = None if settings.serverless else asyncio.create_task(_periodic_sync())
    try:
        yield
    finally:
        if task is not None:
            task.cancel()
        await persistence.close()


app = FastAPI(title=settings.PROJECT_NAME, version=settings.VERSION, lifespan=lifespan,
              docs_url="/api/docs", openapi_url="/api/openapi.json", redoc_url=None)
register_error_handlers(app)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def save_after_writes(request: Request, call_next):
    """Data is kept in memory; save after every request that may have changed it."""
    await persistence.ensure_ready(apply_migrations)  # in case start-up hooks did not run (serverless)
    if settings.serverless:
        await persistence.refresh_if_stale()
    response = await call_next(request)
    if request.method in WRITE_METHODS and request.url.path.startswith("/api"):
        if settings.serverless:
            await persistence.sync_now()  # the instance may be frozen as soon as the reply is sent
        else:
            persistence.schedule_sync()
    return response


@app.get("/api/health", tags=["health"])
async def health():
    return {"status": "healthy", "timestamp": now_iso(), "service": f"{settings.PROJECT_NAME} (FastAPI)"}


for module in (auth, employees, organization, onboarding, documents, attendance, leave_expenses, payroll,
               tax_insurance, recruitment, company):
    app.include_router(module.router, prefix="/api")

# Public files: company logos and policy PDFs. Employee documents and resumes are only served through the API.
@app.get("/uploads/{kind}/{name}", include_in_schema=False)
async def public_upload(kind: str, name: str):
    if kind not in (LOGOS, POLICIES):
        raise ApiError(404, "File not found.")
    path = await asyncio.to_thread(stored_path, kind, name)
    if path is None:
        raise ApiError(404, "File not found.")
    return FileResponse(path)
