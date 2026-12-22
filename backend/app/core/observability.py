"""Logging, request IDs and error responses for the API (decisions.md D-043).

- Logs are JSON lines on stdout (one object per line), so `docker compose logs backend` stays readable
  and any log tool can filter by field.
- Every request gets a request ID: the caller's `X-Request-ID` if it is safe, otherwise a new UUID.
  It is sent back in the `X-Request-ID` header, added to every log line of that request and to every
  error body, so a user can quote it and we can find the matching log lines.
- Error bodies keep FastAPI's shape and add the ID: {"detail": "...", "request_id": "..."}.
  An unexpected crash returns 500 "Internal server error" without internals; the traceback goes to the
  log only.
- One log line per request (method, path, status, duration, user). /health is logged at DEBUG only,
  because Docker polls it every few seconds. Request bodies, passwords and tokens are never logged.
"""

import json
import logging
import re
import sys
import time
import uuid
from contextvars import ContextVar
from datetime import UTC, datetime

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.services.errors import ServiceError

REQUEST_ID_HEADER = "X-Request-ID"
_SAFE_ID = re.compile(r"^[A-Za-z0-9-]{1,64}$")  # anything else (spaces, newlines, long) is replaced

# The current request's ID, readable from any log call made while handling that request.
request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# Stamp the request ID onto every log record when it is created (not when it is written), so the ID is
# right even if a handler formats the record later or in another thread.
_default_record_factory = logging.getLogRecordFactory()


def _record_with_request_id(*args, **kwargs) -> logging.LogRecord:
    record = _default_record_factory(*args, **kwargs)
    record.request_id = request_id_var.get()
    return record


logging.setLogRecordFactory(_record_with_request_id)

# Extra fields copied from a log call's `extra={...}` into the JSON line.
EXTRA_FIELDS = ("method", "path", "status", "duration_ms", "user_id")

log = logging.getLogger("app.request")


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        line = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = getattr(record, "request_id", None)
        if request_id:
            line["request_id"] = request_id
        for field in EXTRA_FIELDS:
            if hasattr(record, field):
                line[field] = getattr(record, field)
        if record.exc_info:
            line["exception"] = self.formatException(record.exc_info)
        return json.dumps(line, default=str)


SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",       # API answers hold cost data and tokens: never cache them
}


def setup_logging(level: str = "INFO") -> None:
    """Send all logs (ours and uvicorn's) as JSON lines to stdout."""
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    handler.set_name("costlens-json")
    root = logging.getLogger()
    # Replace only our own handler (safe to call twice; leaves other handlers such as pytest's alone).
    for old in [h for h in root.handlers if h.get_name() == "costlens-json"]:
        root.removeHandler(old)
    root.addHandler(handler)
    root.setLevel(level.upper())
    for name in ("uvicorn", "uvicorn.error"):
        logging.getLogger(name).handlers = []      # let them go through the JSON root handler
        logging.getLogger(name).propagate = True
    # uvicorn's own access log would duplicate our per-request line (and has no request ID)
    logging.getLogger("uvicorn.access").disabled = True


def _request_id(request: Request) -> str:
    incoming = request.headers.get(REQUEST_ID_HEADER, "")
    return incoming if _SAFE_ID.match(incoming) else str(uuid.uuid4())


def _error(status: int, detail, request_id: str | None, headers: dict | None = None) -> JSONResponse:
    body = {"detail": detail, "request_id": request_id}
    return JSONResponse(jsonable_encoder(body), status_code=status, headers=headers)


def install_request_handling(app: FastAPI) -> None:
    """Add the request-ID/logging middleware and the error handlers to an app.
    Call it BEFORE adding CORSMiddleware, so CORS stays outermost and error responses keep CORS headers."""

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = _request_id(request)
        request.state.request_id = request_id
        token = request_id_var.set(request_id)
        start = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception:
                # Anything not turned into an HTTP error by an endpoint: log the traceback, hide it.
                log.exception("unhandled error", extra={"method": request.method, "path": request.url.path})
                response = _error(500, "Internal server error", request_id)
            response.headers[REQUEST_ID_HEADER] = request_id
            for name, value in SECURITY_HEADERS.items():       # browser hardening on every API answer
                response.headers.setdefault(name, value)
            duration_ms = round((time.perf_counter() - start) * 1000, 1)
            status = response.status_code
            if request.url.path.startswith("/health"):
                level = logging.DEBUG
            elif status >= 500:
                level = logging.ERROR
            elif status >= 400:
                level = logging.WARNING
            else:
                level = logging.INFO
            log.log(level, f"{request.method} {request.url.path} {status}", extra={
                "method": request.method, "path": request.url.path, "status": status,
                "duration_ms": duration_ms, "user_id": getattr(request.state, "user_id", None),
            })
            return response
        finally:
            request_id_var.reset(token)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        return _error(exc.status_code, exc.detail, getattr(request.state, "request_id", None),
                      getattr(exc, "headers", None))

    @app.exception_handler(ServiceError)
    async def service_error(request: Request, exc: ServiceError) -> JSONResponse:
        # Errors raised by the service layer (not found, not allowed, ...) carry their own status code.
        headers = {"WWW-Authenticate": "Bearer"} if exc.status_code == 401 else None
        if retry_after := getattr(exc, "retry_after", None):
            headers = {"Retry-After": str(retry_after)}
        return _error(exc.status_code, exc.detail, getattr(request.state, "request_id", None), headers)

    @app.exception_handler(RequestValidationError)
    async def validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        return _error(422, exc.errors(), getattr(request.state, "request_id", None))
