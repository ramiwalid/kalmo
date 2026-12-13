from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.concurrency import run_in_threadpool
from fastapi.routing import APIRoute

from app.api import account, assistant, foods, log, progress, solver
from app.core.db import SessionLocal
from app.services import food_search


def _warm_up() -> None:
    """Load the embedding model and vocabulary now, not on the first user's search."""
    with SessionLocal() as db:
        food_search.search(db, 0, "chicken breast", 1)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    await run_in_threadpool(_warm_up)
    yield


def _operation_id(route: APIRoute) -> str:
    return route.name


app = FastAPI(
    title="Adaptive nutrition API", lifespan=lifespan, generate_unique_id_function=_operation_id
)
for module in (account, foods, log, progress, solver, assistant):
    app.include_router(module.router, prefix="/api")


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
