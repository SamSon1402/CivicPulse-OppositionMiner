"""Scans: trigger a scan (background task), poll its status."""

from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.db import Project, Scan
from app.models.schemas import ScanCreate, ScanResponse, ScanStatus
from app.services.scan_orchestrator import ScanOrchestrator


router = APIRouter()
log = structlog.get_logger()


@router.post(
    "",
    response_model=ScanResponse,
    summary="Trigger a scan (background)",
    description=(
        "Creates a Scan row and dispatches the orchestrator as a background "
        "task. Returns immediately with `status=running`. Poll GET /scans/{id} "
        "for completion. In a production deployment this dispatches to arq + "
        "Redis instead of FastAPI's BackgroundTasks."
    ),
)
async def trigger_scan(
    body: ScanCreate,
    background: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
) -> ScanResponse:
    project = (
        await db.execute(select(Project).where(Project.id == body.project_id))
    ).scalar_one_or_none()
    if project is None:
        raise HTTPException(status_code=404, detail="Project not found.")

    scan = Scan(
        id=uuid4(),
        project_id=body.project_id,
        lookback_days=body.lookback_days,
        status="running",
    )
    db.add(scan)
    await db.commit()
    await db.refresh(scan)

    background.add_task(_run_orchestrator, scan.id)
    log.info("scan.queued", scan_id=str(scan.id), project=str(body.project_id))

    return _to_response(scan)


@router.get("/{scan_id}", response_model=ScanResponse)
async def get_scan(scan_id: UUID, db: AsyncSession = Depends(get_db)) -> ScanResponse:
    scan = (
        await db.execute(select(Scan).where(Scan.id == scan_id))
    ).scalar_one_or_none()
    if scan is None:
        raise HTTPException(status_code=404, detail="Scan not found.")
    return _to_response(scan)


async def _run_orchestrator(scan_id: UUID) -> None:
    """Background task — orchestrator manages its own DB context."""
    orchestrator = ScanOrchestrator()
    await orchestrator.run(scan_id)


def _to_response(s: Scan) -> ScanResponse:
    return ScanResponse(
        id=s.id,
        project_id=s.project_id,
        status=ScanStatus(s.status),
        lookback_days=s.lookback_days,
        docs_fetched=s.docs_fetched,
        docs_relevant=s.docs_relevant,
        started_at=s.started_at,
        finished_at=s.finished_at,
        error=s.error,
    )
