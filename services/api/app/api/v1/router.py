"""Version 1 API router registration."""

from __future__ import annotations

from fastapi import APIRouter

from app.api.v1 import health
from app.api.v1.endpoints import agents, analytics, calls, demo_import, policies

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(agents.router)
api_router.include_router(calls.router)
api_router.include_router(policies.router)
api_router.include_router(analytics.router)
api_router.include_router(demo_import.router)
