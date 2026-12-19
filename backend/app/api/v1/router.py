from fastapi import APIRouter

from app.api.v1 import cases, connectors, reports, reviews, runs, session, sources

api_router = APIRouter(prefix="/api/v1")
for module in (session, cases, sources, runs, reviews, reports, connectors):
    api_router.include_router(module.router)
