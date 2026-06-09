"""FastAPI entrypoint."""

import logging
from contextlib import asynccontextmanager

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import get_settings
from app.routes import feed, projects, risk, scans, topics


settings = get_settings()


def configure_logging() -> None:
    processors: list[structlog.types.Processor] = [
        structlog.contextvars.merge_contextvars,
        structlog.processors.add_log_level,
        structlog.processors.TimeStamper(fmt="iso"),
    ]
    if settings.app_env == "local":
        processors.append(structlog.dev.ConsoleRenderer())
    else:
        processors.append(structlog.processors.JSONRenderer())

    structlog.configure(
        processors=processors,
        wrapper_class=structlog.make_filtering_bound_logger(
            getattr(logging, settings.log_level.upper())
        ),
        cache_logger_on_first_use=True,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    configure_logging()
    log = structlog.get_logger()
    log.info(
        "startup",
        env=settings.app_env,
        model=settings.anthropic_model,
        mock=settings.mock_mode,
    )
    yield
    log.info("shutdown")


app = FastAPI(
    title="CivicPulse-OppositionMiner",
    description=(
        "Multilingual civic-discourse miner for Brussels real-estate projects. "
        "Aggregates council minutes, public inquiries, press, and social to score "
        "opposition risk before filing — every quote sourced and timestamped."
    ),
    version="0.1.0",
    lifespan=lifespan,
    docs_url="/docs",
    redoc_url=None,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)


@app.get("/healthz", tags=["meta"])
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/readyz", tags=["meta"])
async def readyz() -> dict[str, str]:
    return {"status": "ready"}


app.include_router(projects.router, prefix="/v1/projects", tags=["projects"])
app.include_router(scans.router, prefix="/v1/scans", tags=["scans"])
app.include_router(feed.router, prefix="/v1/feed", tags=["feed"])
app.include_router(risk.router, prefix="/v1/risk", tags=["risk"])
app.include_router(topics.router, prefix="/v1", tags=["topics"])
