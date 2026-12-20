import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware
from fastapi.routing import APIRoute
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.api import account, assistant, foods, log, progress, solver, supplements
from app.core.auth import DB
from app.core.config import get_settings
from app.core.db import SessionLocal
from app.services import food_search

logger = logging.getLogger(__name__)


def _warm_up() -> None:
    """Load the embedding model and vocabulary now, not on the first user's search."""
    try:
        with SessionLocal() as db:
            food_search.search(db, 0, "chicken breast", 1)
    except SQLAlchemyError:
        # Start anyway, so /api/health can say what's wrong.
        logger.exception("The database isn't ready")


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await run_in_threadpool(_warm_up)
    yield


def _operation_id(route: APIRoute) -> str:
    return route.name


settings = get_settings()
app = FastAPI(
    title="Kalmo API",
    lifespan=lifespan,
    generate_unique_id_function=_operation_id,
    openapi_url=None if settings.production else "/openapi.json",  # also turns off /docs
)
# The web app calls the API through its own domain (see frontend/next.config.ts), which needs no
# CORS. This is for pages that call it directly.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Content-Type"],
)


@app.middleware("http")
async def never_cache(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Every answer is personal. Vercel caches proxied responses unless told not to."""
    response = await call_next(request)
    response.headers["Cache-Control"] = "private, no-store"
    return response


for module in (account, foods, log, progress, solver, supplements, assistant):
    app.include_router(module.router, prefix="/api")


@app.get("/health", include_in_schema=False)  # for the host's healthcheck
@app.get("/api/health", include_in_schema=False)  # reachable through the web app's domain
def health(db: DB) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError as e:
        raise HTTPException(503, "Database unavailable") from e
    return {"status": "ok"}
