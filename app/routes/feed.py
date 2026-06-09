"""GET /v1/feed/{project_id} — the chronological feed of clipped quotes."""

from uuid import UUID

import structlog
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.database import get_db
from app.models.schemas import (
    FeedResponse,
    QuoteResponse,
    Sentiment,
    SourceKind,
)


router = APIRouter()
log = structlog.get_logger()


@router.get(
    "/{project_id}",
    response_model=FeedResponse,
    summary="Quote feed for a project (most recent first)",
)
async def get_feed(
    project_id: UUID,
    sentiment: Sentiment | None = Query(default=None),
    source_kind: SourceKind | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: AsyncSession = Depends(get_db),
) -> FeedResponse:
    where = ["q.project_id = :pid"]
    params: dict = {"pid": project_id, "limit": limit, "offset": offset}
    if sentiment:
        where.append("q.sentiment = :sentiment")
        params["sentiment"] = sentiment.value
    if source_kind:
        where.append("d.source_kind = :source_kind")
        params["source_kind"] = source_kind.value

    where_sql = " AND ".join(where)

    rows = (
        await db.execute(
            text(
                f"""
                SELECT
                    q.id, q.sentiment, q.sentiment_score, q.quote_text,
                    q.speaker, q.speaker_role, q.topics, q.language,
                    d.source_kind, d.source_name, d.source_url, d.published_at
                FROM quotes q
                JOIN documents d ON d.id = q.document_id
                WHERE {where_sql}
                ORDER BY d.published_at DESC NULLS LAST
                LIMIT :limit OFFSET :offset
                """
            ),
            params,
        )
    ).mappings().all()

    if not rows and offset == 0:
        # Distinguish "no data yet" from "filtered out".
        any_rows = (
            await db.execute(
                text("SELECT 1 FROM quotes WHERE project_id = :pid LIMIT 1"),
                {"pid": project_id},
            )
        ).first()
        if not any_rows:
            raise HTTPException(
                status_code=404,
                detail="No quotes for this project yet — run a scan first.",
            )

    items = [
        QuoteResponse(
            id=r["id"],
            sentiment=Sentiment(r["sentiment"]),
            sentiment_score=float(r["sentiment_score"]),
            quote_text=r["quote_text"],
            speaker=r["speaker"],
            speaker_role=r["speaker_role"],
            topics=list(r["topics"] or []),
            language=r["language"],
            source_kind=SourceKind(r["source_kind"]),
            source_name=r["source_name"],
            source_url=r["source_url"],
            published_at=r["published_at"],
        )
        for r in rows
    ]

    total = (
        await db.execute(
            text(f"SELECT COUNT(*) AS n FROM quotes q JOIN documents d ON d.id = q.document_id WHERE {where_sql}"),
            params,
        )
    ).mappings().one()["n"]

    return FeedResponse(project_id=project_id, total=total, items=items)
