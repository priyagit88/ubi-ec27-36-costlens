"""FastAPI entry point. Routers are added per domain area as the project grows."""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.observability import REQUEST_ID_HEADER, install_request_handling, setup_logging
from app.routers import (
    anomalies,
    assistant,
    audit,
    auth,
    budgets,
    costs,
    health,
    pipeline,
    recommendations,
)

settings = get_settings()
setup_logging(settings.log_level)
if settings.secret_is_placeholder:
    logging.getLogger("app").warning("JWT_SECRET is a placeholder: fine for a demo, never for a deployment "
                                      "(set APP_ENV=production to make this an error)")

app = FastAPI(
    title="CostLens API",
    description="Multi-cloud FinOps cost intelligence (UBI-EC27-36)",
    version="0.1.0",
)

# Request IDs, one JSON log line per request, error bodies with the request ID (decisions.md D-043).
# Installed before CORS so CORS stays the outermost layer and error responses still get CORS headers.
install_request_handling(app)

# CORS: only the frontend origins listed in CORS_ORIGINS may call the API from a browser.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=[REQUEST_ID_HEADER],  # so the browser may read the request ID header
)

app.include_router(health.router)
app.include_router(auth.router)
app.include_router(costs.router)
app.include_router(anomalies.router)
app.include_router(budgets.router)
app.include_router(pipeline.router)
app.include_router(audit.router)
app.include_router(assistant.router)
app.include_router(recommendations.router)
