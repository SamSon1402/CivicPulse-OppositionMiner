"""GET /v1/risk/{project_id} — most-recent risk score with drivers."""

from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.schemas import RiskBand, RiskDriver, RiskResponse


router = APIRouter()
log = structlog.get_logger()


@router.get(
    "/{project_id}",
    response_model=RiskResponse,
    summary="Most recent risk score for a project",
)
async def get_risk(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> RiskResponse:
    row = (
        await db.execute(
            text(
                """
                SELECT id, scan_id, score, band, p_appeal_filed,
                       p_council_reject, drivers, computed_at
                FROM risk_scores
                WHERE project_id = :pid
                ORDER BY computed_at DESC
                LIMIT 1
                """
            ),
            {"pid": project_id},
        )
    ).mappings().one_or_none()

    if row is None:
        raise HTTPException(
            status_code=404,
            detail="No risk score yet — run a scan first.",
        )

    return RiskResponse(
        project_id=project_id,
        scan_id=row["scan_id"],
        score=row["score"],
        band=RiskBand(row["band"]),
        p_appeal_filed=float(row["p_appeal_filed"]),
        p_council_reject=float(row["p_council_reject"]),
        as_of=row["computed_at"],
        drivers=[RiskDriver(**d) for d in row["drivers"]],
    )
