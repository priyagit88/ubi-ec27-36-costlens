"""Health checks (decisions.md D-043, D-052). Three endpoints, because three different callers ask:

- GET /health/live   is the process running? No dependencies, answers at once. For "restart me if dead".
- GET /health/ready  can it serve requests? 200 only while the database answers, else 503. Docker uses this,
                     and the pipeline waits for it (migrations are done before the API starts).
- GET /health        the full picture for people and the Data health page: database, AI models, version,
                     uptime. Always 200 while the process runs, so the app keeps working without the AI.

The AI check never slows these down: it runs in a worker thread with a hard time limit and its answer is
cached for a few seconds, so an unreachable Ollama can't make the health check slower than Docker allows.
"""

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from concurrent.futures import TimeoutError as FutureTimeout
from typing import Literal

from fastapi import APIRouter, Request, Response
from pydantic import BaseModel, Field

from app import db
from app.core.llm import get_llm

router = APIRouter(tags=["health"])
STARTED = time.monotonic()

AI_WAIT_SECONDS = 1.5     # the most a request waits for the AI check
AI_CACHE_SECONDS = 10.0   # how long an answer is reused


class AICheck:
    """The AI model status, checked off the request thread, with a time limit and a short cache."""

    def __init__(self, wait: float = AI_WAIT_SECONDS, ttl: float = AI_CACHE_SECONDS):
        self.wait, self.ttl = wait, ttl
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ai-health")
        self._lock = threading.Lock()
        self._future: Future | None = None
        self._value, self._at = "down", float("-inf")

    def reset(self) -> None:
        with self._lock:
            self._value, self._at = "down", float("-inf")

    def get(self) -> str:
        with self._lock:
            if time.monotonic() - self._at < self.ttl:
                return self._value
            if self._future is None or self._future.done():  # no second check behind a slow one
                self._future = self._pool.submit(lambda: get_llm().status())
            future = self._future
        try:
            value = future.result(timeout=self.wait)
        except FutureTimeout:
            return "down"  # still running: report down, do not cache
        except Exception:
            value = "down"
        with self._lock:
            self._value, self._at = value, time.monotonic()
        return value


ai_check = AICheck()


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded", "down"] = Field(
        description="ok = everything works; degraded = the API and database work but the AI models don't "
                    "(cost pages work, assistant and agent do not); down = the database is unreachable.")
    version: str
    uptime_seconds: int
    database: Literal["up", "down"]
    database_ms: float | None = Field(description="How long the database check took; null when it is down.")
    ai: Literal["up", "no_model", "down"] = Field(
        description="Local language models (Ollama): up = ready; no_model = Ollama runs but a model is "
                    "still downloading or missing; down = Ollama not reachable.")


class Alive(BaseModel):
    status: Literal["ok"]


class Ready(BaseModel):
    status: Literal["ok", "down"]
    database: Literal["up", "down"]


def _database() -> tuple[Literal["up", "down"], float | None]:
    start = time.perf_counter()
    up = db.database_is_up()
    return ("up", round((time.perf_counter() - start) * 1000, 1)) if up else ("down", None)


@router.get("/health/live", response_model=Alive)
def live() -> Alive:
    """Liveness: the process answers. Checks nothing else."""
    return Alive(status="ok")


@router.get("/health/ready", response_model=Ready, responses={503: {"model": Ready}})
def ready(response: Response) -> Ready:
    """Readiness: 200 while the database answers, 503 when it doesn't. The AI is not part of it."""
    database, _ = _database()
    if database == "down":
        response.status_code = 503
        return Ready(status="down", database="down")
    return Ready(status="ok", database="up")


@router.get("/health", response_model=HealthResponse)
def health(request: Request) -> HealthResponse:
    """Everything in one answer. 200 whenever the API process runs; `status` says how well it is doing."""
    database, database_ms = _database()
    ai = ai_check.get()
    status = "down" if database == "down" else "ok" if ai == "up" else "degraded"
    return HealthResponse(status=status, version=request.app.version,
                          uptime_seconds=int(time.monotonic() - STARTED),
                          database=database, database_ms=database_ms, ai=ai)  # type: ignore[arg-type]
