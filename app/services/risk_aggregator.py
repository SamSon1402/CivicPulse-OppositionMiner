"""Risk aggregator.

The whole point of this module: the score is a deterministic function of
upstream signals. Same inputs in → same score out. No LLM call, no
hidden state. Two scans on the same corpus must produce the same score; if
they don't, *that* is the bug worth surfacing.

The weights below are tunable. They live as code (not as a table) on purpose:
changes to the scoring policy should go through code review, not a CMS form.

## Formula

The score is in [0, 100], higher = more opposition risk. It's the weighted
sum of four signal layers:

  - TOPIC_PRESSURE     (0..40)  Volume-weighted negative-topic mass.
  - HIGH_INFLUENCE_OPP (0..25)  Number of high-influence actors against.
  - APPEAL_LANGUAGE    (0..20)  Mentions of recours/court/appeal terms.
  - SENTIMENT_TREND    (0..15)  Slope of the last-90-days vs all-time sentiment.

We surface the *drivers* in the response so a developer can audit why the
score is what it is.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.db import RiskScore


log = structlog.get_logger()


# Weights — bump these to tune the policy. Keep them rational so the math
# stays auditable: max possible = 40 + 25 + 20 + 15 = 100.
WEIGHT_TOPIC_PRESSURE = 40
WEIGHT_HIGH_INFLUENCE_OPP = 25
WEIGHT_APPEAL_LANGUAGE = 20
WEIGHT_SENTIMENT_TREND = 15

# Topics that count as "negative pressure" — opposition vocabulary.
NEGATIVE_TOPICS = {
    "hauteur_excessive",
    "patrimoine",
    "concertation_insuffisante",
    "gabarit_quartier",
    "ombrage",
    "recours_juridique",
    "precedent_juridique",
}


class RiskAggregator:
    def __init__(self, db: AsyncSession) -> None:
        self.db = db

    async def compute_and_persist(self, project_id: UUID, scan_id: UUID) -> RiskScore:
        topic_counts = await self._topic_counts(project_id)
        actor_rows = await self._actor_rows(project_id)
        appeal_count = await self._appeal_mentions(project_id)
        trend_slope = await self._sentiment_trend(project_id)

        # ── 1. Topic pressure ──────────────────────────────────────────
        neg_doc_count = sum(c for t, c in topic_counts.items() if t in NEGATIVE_TOPICS)
        topic_score = _saturate(neg_doc_count / 80) * WEIGHT_TOPIC_PRESSURE

        # ── 2. High-influence opposition ───────────────────────────────
        hi_opp = sum(
            1 for r in actor_rows
            if r["influence"] == "high" and r["stance"] == "against"
        )
        hi_score = _saturate(hi_opp / 4) * WEIGHT_HIGH_INFLUENCE_OPP

        # ── 3. Appeal language ─────────────────────────────────────────
        appeal_score = _saturate(appeal_count / 15) * WEIGHT_APPEAL_LANGUAGE

        # ── 4. Sentiment trend ─────────────────────────────────────────
        # trend_slope ∈ [-1, +1]; negative = worsening over the last 90 days.
        trend_pressure = max(0.0, -trend_slope)  # only worsening counts
        trend_score = _saturate(trend_pressure) * WEIGHT_SENTIMENT_TREND

        total = round(topic_score + hi_score + appeal_score + trend_score)
        band = "low" if total < 40 else ("moderate" if total < 70 else "high")

        # ── Probabilities are calibrated from the same signals.
        # These are simple linear maps; a real deployment would learn them
        # from a labelled set of historical permits + appeal outcomes.
        p_appeal = round(min(0.95, 0.10 + (total / 100) * 0.85), 3)
        p_council = round(min(0.85, 0.05 + (hi_opp / 6) * 0.6), 3)

        drivers = self._build_drivers(topic_counts, actor_rows, appeal_count, trend_slope)

        record = RiskScore(
            id=uuid4(),
            project_id=project_id,
            scan_id=scan_id,
            score=total,
            band=band,
            p_appeal_filed=p_appeal,
            p_council_reject=p_council,
            drivers=drivers,
        )
        self.db.add(record)
        await self.db.flush()
        log.info(
            "risk.computed",
            project=str(project_id),
            score=total,
            band=band,
            hi_opp=hi_opp,
            neg_topics=neg_doc_count,
        )
        return record

    # ─────────────────────────────────────────────────────────────────────
    # Signal extractors
    # ─────────────────────────────────────────────────────────────────────

    async def _topic_counts(self, project_id: UUID) -> dict[str, int]:
        rows = (
            await self.db.execute(
                text(
                    """
                    SELECT topic, COUNT(*) AS n
                    FROM quotes q, jsonb_array_elements_text(q.topics) AS topic
                    WHERE q.project_id = :pid
                    GROUP BY topic
                    """
                ),
                {"pid": project_id},
            )
        ).mappings().all()
        return {r["topic"]: r["n"] for r in rows}

    async def _actor_rows(self, project_id: UUID) -> list[dict]:
        rows = (
            await self.db.execute(
                text(
                    "SELECT name, influence, stance FROM actors WHERE project_id = :pid"
                ),
                {"pid": project_id},
            )
        ).mappings().all()
        return [dict(r) for r in rows]

    async def _appeal_mentions(self, project_id: UUID) -> int:
        rows = (
            await self.db.execute(
                text(
                    """
                    SELECT COUNT(*) AS n
                    FROM quotes
                    WHERE project_id = :pid
                      AND (
                        quote_text ILIKE '%recours%' OR
                        quote_text ILIKE '%appel%' OR
                        quote_text ILIKE '%conseil d''état%' OR
                        quote_text ILIKE '%raad van state%' OR
                        quote_text ILIKE '%aanvechten%' OR
                        quote_text ILIKE '%aanvaardbaar%' OR
                        quote_text ILIKE '%retrait%' OR
                        quote_text ILIKE '%moratoire%'
                      )
                    """
                ),
                {"pid": project_id},
            )
        ).mappings().one()
        return int(rows["n"])

    async def _sentiment_trend(self, project_id: UUID) -> float:
        """Last-90d mean sentiment minus all-time mean. Negative = worsening."""
        cutoff = datetime.now(tz=timezone.utc) - timedelta(days=90)
        rows = (
            await self.db.execute(
                text(
                    """
                    SELECT
                        AVG(CASE WHEN created_at >= :cutoff THEN sentiment_score END)::float AS recent,
                        AVG(sentiment_score)::float AS overall
                    FROM quotes
                    WHERE project_id = :pid
                    """
                ),
                {"pid": project_id, "cutoff": cutoff},
            )
        ).mappings().one()
        recent = rows["recent"]
        overall = rows["overall"]
        if recent is None or overall is None:
            return 0.0
        return float(recent - overall)

    # ─────────────────────────────────────────────────────────────────────
    # Driver breakdown for the response
    # ─────────────────────────────────────────────────────────────────────

    def _build_drivers(
        self,
        topic_counts: dict[str, int],
        actor_rows: list[dict],
        appeal_count: int,
        trend_slope: float,
    ) -> list[dict]:
        drivers: list[dict] = []

        # Top 3 negative topics by volume.
        neg_topics = sorted(
            ((t, n) for t, n in topic_counts.items() if t in NEGATIVE_TOPICS),
            key=lambda x: -x[1],
        )[:3]
        for t, n in neg_topics:
            drivers.append(
                {"layer": "topic", "name": _topic_label(t), "weight": min(0.40, n / 200),
                 "doc_count": n, "direction": "up"}
            )

        # Top high-influence opposition actors.
        hi_opp_actors = [a for a in actor_rows if a["influence"] == "high" and a["stance"] == "against"]
        for a in hi_opp_actors[:3]:
            drivers.append(
                {"layer": "actor", "name": a["name"], "weight": 0.18,
                 "influence": "high", "direction": "up"}
            )

        if appeal_count > 0:
            drivers.append(
                {"layer": "source", "name": "Appeal-language mentions",
                 "weight": min(0.20, appeal_count / 75),
                 "doc_count": appeal_count, "direction": "up"}
            )

        if trend_slope < -0.05:
            drivers.append(
                {"layer": "trend", "name": "Sentiment worsening (last 90 days)",
                 "weight": min(0.15, abs(trend_slope) * 0.5), "direction": "up"}
            )
        elif trend_slope > 0.05:
            drivers.append(
                {"layer": "trend", "name": "Sentiment improving (last 90 days)",
                 "weight": min(0.10, abs(trend_slope) * 0.4), "direction": "down"}
            )

        return drivers


# ────────────────────────────────────────────────────────────────────────────
# Helpers
# ────────────────────────────────────────────────────────────────────────────


def _saturate(x: float) -> float:
    """Clamp to [0, 1]. Used so a single huge signal can't overflow the score."""
    return max(0.0, min(1.0, x))


_TOPIC_LABELS = {
    "hauteur_excessive": "Hauteur excessive",
    "patrimoine": "Patrimoine / Heritage",
    "concertation_insuffisante": "Concertation insuffisante",
    "gabarit_quartier": "Gabarit du quartier",
    "precedent_juridique": "Précédent juridique",
    "mobilite": "Mobilité",
    "ombrage": "Ombrage / lumière",
    "recours_juridique": "Recours juridique",
    "logement": "Logement",
    "densification": "Densification",
    "mixite": "Mixité",
    "autre": "Autre",
}


def _topic_label(code: str) -> str:
    return _TOPIC_LABELS.get(code, code)
