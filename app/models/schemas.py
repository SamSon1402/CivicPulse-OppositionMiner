"""Pydantic schemas — API contracts."""

from datetime import datetime
from enum import StrEnum
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


# ───────────────────────────────────────────────────────────────────────────
# Enums
# ───────────────────────────────────────────────────────────────────────────


class SourceKind(StrEnum):
    COUNCIL = "council"
    INQUIRY = "inquiry"
    PRESS = "press"
    SOCIAL = "social"


class Sentiment(StrEnum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


class Stance(StrEnum):
    AGAINST = "against"
    FOR = "for"
    MIXED = "mixed"
    UNKNOWN = "unknown"


class Influence(StrEnum):
    HIGH = "high"
    MED = "med"
    LOW = "low"


class ScanStatus(StrEnum):
    PENDING = "pending"
    RUNNING = "running"
    DONE = "done"
    FAILED = "failed"


class RiskBand(StrEnum):
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"


# ───────────────────────────────────────────────────────────────────────────
# Projects
# ───────────────────────────────────────────────────────────────────────────


class ProjectCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    address: str = Field(min_length=3, max_length=300)
    storeys: int | None = Field(default=None, gt=0, lt=80)
    gfa_m2: float | None = Field(default=None, gt=0)
    filing_window: str | None = Field(default=None, examples=["2026-Q3"])
    keywords: list[str] = Field(
        default_factory=list,
        description="Alternate project names / nicknames / dev IDs to match on.",
    )


class ProjectResponse(BaseModel):
    id: UUID
    name: str
    address: str
    commune: str | None
    storeys: int | None
    gfa_m2: float | None
    filing_window: str | None
    keywords: list[str]
    created_at: datetime


# ───────────────────────────────────────────────────────────────────────────
# Scans
# ───────────────────────────────────────────────────────────────────────────


class ScanCreate(BaseModel):
    project_id: UUID
    lookback_days: int = Field(default=1080, ge=7, le=3650)


class ScanResponse(BaseModel):
    id: UUID
    project_id: UUID
    status: ScanStatus
    lookback_days: int
    docs_fetched: int
    docs_relevant: int
    started_at: datetime
    finished_at: datetime | None
    error: str | None


# ───────────────────────────────────────────────────────────────────────────
# Feed (quotes)
# ───────────────────────────────────────────────────────────────────────────


class QuoteResponse(BaseModel):
    id: UUID
    sentiment: Sentiment
    sentiment_score: float = Field(ge=-1, le=1)
    quote_text: str
    speaker: str | None
    speaker_role: str | None
    topics: list[str]
    language: Literal["fr", "nl", "en"] | None
    source_kind: SourceKind
    source_name: str
    source_url: str
    published_at: datetime | None


class FeedResponse(BaseModel):
    project_id: UUID
    total: int
    items: list[QuoteResponse]


# ───────────────────────────────────────────────────────────────────────────
# Actors + topics
# ───────────────────────────────────────────────────────────────────────────


class ActorResponse(BaseModel):
    id: UUID
    name: str
    role: str | None
    influence: Influence
    stance: Stance
    mention_count: int
    representative_quote: str | None
    last_seen_at: datetime | None


class TopicCount(BaseModel):
    name: str
    count: int
    sentiment_skew: float = Field(
        ge=-1, le=1,
        description="Average sentiment of quotes in this topic. <0 = opposition-leaning.",
    )


# ───────────────────────────────────────────────────────────────────────────
# Risk
# ───────────────────────────────────────────────────────────────────────────


class RiskDriver(BaseModel):
    """One row in the score's breakdown — what's pulling the score up (or down)."""

    layer: Literal["topic", "actor", "source", "trend"]
    name: str
    weight: float = Field(ge=0, le=1, description="Share of the total score from this driver.")
    doc_count: int | None = None
    influence: Influence | None = None
    direction: Literal["up", "down"] = "up"


class RiskResponse(BaseModel):
    project_id: UUID
    scan_id: UUID
    score: int = Field(ge=0, le=100)
    band: RiskBand
    p_appeal_filed: float = Field(ge=0, le=1)
    p_council_reject: float = Field(ge=0, le=1)
    as_of: datetime
    drivers: list[RiskDriver]
