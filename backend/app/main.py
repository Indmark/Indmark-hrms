"""
Indmark HRMS API (FastAPI).

Run from the backend folder:  uvicorn app.main:app --reload --port 8000
"""
import asyncio
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.routes import (
    attendance, auth, company, documents, employees, leave_expenses, onboarding, organization, payroll, recruitment,
    tax_insurance,
)
from app.core.config import settings
from app.core.errors import register_error_handlers
from app.core.utils import now_iso
from app.db import persistence
from app.db.migrations import apply_migrations
from app.services.uploads import LOGOS, POLICIES, folder

PERIODIC_SYNC_SECONDS = 15
WRITE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


async def _periodic_sync() -> None:
    while True:
        await asyncio.sleep(PERIODIC_SYNC_SECONDS)
        await persistence.sync_now()


@asynccontextmanager
async def lifespan(_: FastAPI):
    await asyncio.to_thread(persistence.connect, apply_migrations)
    await persistence.sync_now()  # save start-up imports and fixes straight away
    task = asyncio.create_task(_periodic_sync())
    try:
        yield
    finally:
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
    """Data is kept in memory; schedule a save after every request that may have changed it."""
    response = await call_next(request)
    if request.method in WRITE_METHODS and request.url.path.startswith("/api"):
        persistence.schedule_sync()
    return response


@app.get("/api/health", tags=["health"])
async def health():
    return {"status": "healthy", "timestamp": now_iso(), "service": f"{settings.PROJECT_NAME} (FastAPI)"}


for module in (auth, employees, organization, onboarding, documents, attendance, leave_expenses, payroll,
               tax_insurance, recruitment, company):
    app.include_router(module.router, prefix="/api")

# Public files: company logos and policy PDFs. Employee documents and resumes are only served through the API.
app.mount("/uploads/logos", StaticFiles(directory=folder(LOGOS)), name="logos")
app.mount("/uploads/policies", StaticFiles(directory=folder(POLICIES)), name="policies")
