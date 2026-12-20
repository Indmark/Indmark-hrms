"""
Vercel entry point: serves the FastAPI backend (backend/app) as a serverless function.

vercel.json routes /api/* and /uploads/* here; everything else is the React build from frontend/.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from app.main import app  # noqa: E402  (FastAPI ASGI app picked up by Vercel)

__all__ = ["app"]
