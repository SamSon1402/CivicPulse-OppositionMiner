"""POST / · GET /{id} — projects."""

from uuid import UUID, uuid4

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.db import Project
from app.models.schemas import ProjectCreate, ProjectResponse


router = APIRouter()
log = structlog.get_logger()


@router.post("", response_model=ProjectResponse, summary="Register a project to monitor")
async def create_project(
    body: ProjectCreate,
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    commune = _commune_from_address(body.address)
    p = Project(
        id=uuid4(),
        name=body.name,
        address=body.address,
        commune=commune,
        storeys=body.storeys,
        gfa_m2=body.gfa_m2,
        filing_window=body.filing_window,
        keywords=body.keywords,
    )
    db.add(p)
    await db.commit()
    await db.refresh(p)
    return _to_response(p)


@router.get("/{project_id}", response_model=ProjectResponse)
async def get_project(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> ProjectResponse:
    p = (await db.execute(select(Project).where(Project.id == project_id))).scalar_one_or_none()
    if p is None:
        raise HTTPException(status_code=404, detail="Project not found.")
    return _to_response(p)


def _commune_from_address(address: str) -> str | None:
    """Best-effort commune extraction. For real geocoding we'd hit BruGIS."""
    lower = address.lower()
    for code, name in [
        ("1000", "Bruxelles-Ville"),
        ("1040", "Etterbeek"),
        ("1050", "Ixelles"),
        ("1060", "Saint-Gilles"),
        ("1070", "Anderlecht"),
        ("1080", "Molenbeek-Saint-Jean"),
        ("1180", "Uccle"),
    ]:
        if code in lower:
            return name
    return None


def _to_response(p: Project) -> ProjectResponse:
    return ProjectResponse(
        id=p.id,
        name=p.name,
        address=p.address,
        commune=p.commune,
        storeys=p.storeys,
        gfa_m2=float(p.gfa_m2) if p.gfa_m2 is not None else None,
        filing_window=p.filing_window,
        keywords=list(p.keywords or []),
        created_at=p.created_at,
    )
