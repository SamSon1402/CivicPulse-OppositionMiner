"""GET /v1/topics/{project_id} + GET /v1/actors/{project_id}."""

from uuid import UUID

import structlog
from fastapi import APIRouter, Depends
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.db import Actor
from app.models.schemas import ActorResponse, Influence, Stance, TopicCount


router = APIRouter()
log = structlog.get_logger()


@router.get(
    "/topics/{project_id}",
    response_model=list[TopicCount],
    summary="Topic clusters with sentiment skew",
)
async def topic_counts(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[TopicCount]:
    rows = (
        await db.execute(
            text(
                """
                SELECT
                    topic AS name,
                    COUNT(*)::int AS count,
                    AVG(sentiment_score)::float AS sentiment_skew
                FROM quotes q, jsonb_array_elements_text(q.topics) AS topic
                WHERE q.project_id = :pid
                GROUP BY topic
                ORDER BY count DESC
                """
            ),
            {"pid": project_id},
        )
    ).mappings().all()

    return [
        TopicCount(
            name=r["name"],
            count=int(r["count"]),
            sentiment_skew=round(float(r["sentiment_skew"] or 0), 3),
        )
        for r in rows
    ]


@router.get(
    "/actors/{project_id}",
    response_model=list[ActorResponse],
    summary="Concerned actors, ranked by influence",
)
async def list_actors(
    project_id: UUID,
    db: AsyncSession = Depends(get_db),
) -> list[ActorResponse]:
    # Order influence high > med > low without a CASE block — abuse the
    # alphabetical sort by emitting the right prefixes.
    rows = (
        await db.execute(
            select(Actor)
            .where(Actor.project_id == project_id)
            .order_by(Actor.influence, Actor.mention_count.desc())
        )
    ).scalars().all()

    return [
        ActorResponse(
            id=a.id,
            name=a.name,
            role=a.role,
            influence=Influence(a.influence),
            stance=Stance(a.stance),
            mention_count=a.mention_count,
            representative_quote=a.representative_quote,
            last_seen_at=a.last_seen_at,
        )
        for a in rows
    ]
