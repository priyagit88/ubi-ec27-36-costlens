"""FastAPI entry point. Routers are added per domain area as the project grows."""

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.routers import anomalies, auth, budgets, costs, health, pipeline

settings = get_settings()

app = FastAPI(
    title="CostLens API",
    description="Multi-cloud FinOps cost intelligence (UBI-EC27-36)",
    version="0.1.0",
)

# CORS: only the frontend origins listed in CORS_ORIGINS may call the API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(costs.router)
app.include_router(anomalies.router)
app.include_router(budgets.router)
app.include_router(pipeline.router)
