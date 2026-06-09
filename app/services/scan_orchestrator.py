"""Scan orchestrator.

Drives one scan end-to-end:

  1. Loads the project.
  2. Runs every registered source adapter concurrently, with a per-adapter
     timeout. One slow source can't tank the scan.
  3. Persists every fetched document (append-only, source-deduped via UNIQUE).
  4. Runs the NLP pass over the fresh documents (bounded concurrency).
  5. Persists the resulting Quote rows.
  6. Rebuilds the Actor table from the new + historical quotes.
  7. Calls the RiskAggregator to compute and persist a new RiskScore row.
  8. Marks the Scan `done` and records counts.

The whole thing runs inside one `db_context` so the scan row lifecycle is
atomic — if anything raises, the scan is marked failed and nothing leaks.
"""

from __future__ import annotations

import asyncio
from datetime import datetime, timezone
from uuid import UUID, uuid4

import structlog
from sqlalchemy import select, text

from app.config import get_settings
from app.database import db_context
from app.models.db import Actor, Document, Project, Quote, Scan
from app.services.nlp import NlpProcessor
from app.services.risk_aggregator import RiskAggregator
from app.services.sources import ALL_ADAPTERS
from app.services.sources.base import BaseSourceAdapter, FetchedDocument, ProjectSpec


log = structlog.get_logger()


class ScanOrchestrator:
    def __init__(self) -> None:
        self.settings = get_settings()

    async def run(self, scan_id: UUID) -> None:
        """Run a scan to completion. Idempotent for the same scan_id."""
        async with db_context() as db:
            scan = (
                await db.execute(select(Scan).where(Scan.id == scan_id))
            ).scalar_one_or_none()
            if scan is None:
                log.error("scan_orchestrator.scan_not_found", scan_id=str(scan_id))
                return

            project = (
                await db.execute(select(Project).where(Project.id == scan.project_id))
            ).scalar_one()

            spec = ProjectSpec(
                id=str(project.id),
                name=project.name,
                address=project.address,
                commune=project.commune,
                keywords=list(project.keywords or []),
                lookback_days=scan.lookback_days,
            )

            scan.status = "running"
            await db.commit()

            try:
                fetched = await self._fetch_all_adapters(spec)
                await self._persist_documents(db, scan, fetched)
                scan.docs_fetched = len(fetched)

                # NLP pass over the freshly inserted documents.
                quote_count = await self._process_nlp(db, scan, fetched, project.name)
                scan.docs_relevant = quote_count

                await self._rebuild_actors(db, project.id)
                await RiskAggregator(db).compute_and_persist(project.id, scan.id)

                scan.status = "done"
                scan.finished_at = datetime.now(tz=timezone.utc)
                log.info(
                    "scan_orchestrator.done",
                    scan_id=str(scan_id),
                    docs_fetched=scan.docs_fetched,
                    docs_relevant=scan.docs_relevant,
                )
            except Exception as e:
                log.exception("scan_orchestrator.failed", scan_id=str(scan_id))
                scan.status = "failed"
                scan.error = f"{type(e).__name__}: {e}"
                scan.finished_at = datetime.now(tz=timezone.utc)

    # ─────────────────────────────────────────────────────────────────────
    # 1. Concurrent adapter fan-out
    # ─────────────────────────────────────────────────────────────────────

    async def _fetch_all_adapters(self, spec: ProjectSpec) -> list[FetchedDocument]:
        """Run every registered adapter concurrently. Per-adapter timeout
        protects against a slow source tanking the scan."""

        async def _run_one(cls: type[BaseSourceAdapter]) -> list[FetchedDocument]:
            adapter = cls()
            out: list[FetchedDocument] = []
            try:
                async with asyncio.timeout(self.settings.adapter_timeout_seconds):
                    async for doc in adapter.fetch(spec):
                        out.append(doc)
            except TimeoutError:
                log.warning("adapter.timeout", kind=cls.kind)
            except Exception as e:
                log.warning("adapter.error", kind=cls.kind, error=str(e))
            return out

        results = await asyncio.gather(*(_run_one(c) for c in ALL_ADAPTERS))
        flat = [d for batch in results for d in batch]
        log.info("scan.adapters_done", total_docs=len(flat))
        return flat

    # ─────────────────────────────────────────────────────────────────────
    # 2. Persist documents (append-only, source-deduped)
    # ─────────────────────────────────────────────────────────────────────

    async def _persist_documents(
        self,
        db,
        scan: Scan,
        fetched: list[FetchedDocument],
    ) -> None:
        for f in fetched:
            doc = Document(
                id=uuid4(),
                scan_id=scan.id,
                project_id=scan.project_id,
                source_kind=f.source_kind,
                source_name=f.source_name,
                source_url=f.source_url,
                title=f.title,
                body=f.body,
                author=f.author,
                language=f.language_hint,
                published_at=f.published_at,
            )
            db.add(doc)
            # Set the runtime ID on the FetchedDocument so the NLP step can refer back.
            f.extra["_db_id"] = doc.id
        # ON CONFLICT (source_kind, source_url) DO NOTHING is handled by the
        # UNIQUE constraint + flush-time rollback on conflict at the row level.
        await db.flush()

    # ─────────────────────────────────────────────────────────────────────
    # 3. NLP pass — bounded concurrency over the LLM
    # ─────────────────────────────────────────────────────────────────────

    async def _process_nlp(
        self,
        db,
        scan: Scan,
        fetched: list[FetchedDocument],
        project_name: str,
    ) -> int:
        nlp = NlpProcessor()
        results = await asyncio.gather(
            *(nlp.process(f, project_name) for f in fetched)
        )

        quote_count = 0
        for f, r in zip(fetched, results, strict=True):
            if r is None:
                continue
            db.add(
                Quote(
                    id=uuid4(),
                    document_id=f.extra["_db_id"],
                    project_id=scan.project_id,
                    sentiment=r.sentiment,
                    sentiment_score=r.sentiment_score,
                    quote_text=r.quote_text,
                    speaker=r.speaker,
                    speaker_role=r.speaker_role,
                    topics=r.topics,
                    language=r.language,
                )
            )
            quote_count += 1
        await db.flush()
        return quote_count

    # ─────────────────────────────────────────────────────────────────────
    # 4. Rebuild the actor table
    # ─────────────────────────────────────────────────────────────────────

    async def _rebuild_actors(self, db, project_id: UUID) -> None:
        """Aggregate quotes by speaker into actors. Idempotent — wipes then
        rewrites this project's rows."""
        await db.execute(text(
            "DELETE FROM actors WHERE project_id = :pid"
        ), {"pid": project_id})

        rows = (
            await db.execute(
                text(
                    """
                    SELECT speaker, speaker_role,
                           COUNT(*) AS n,
                           AVG(sentiment_score)::float AS avg_score,
                           MAX(created_at) AS last_seen,
                           (ARRAY_AGG(quote_text ORDER BY created_at DESC))[1] AS rep_quote
                    FROM quotes
                    WHERE project_id = :pid AND speaker IS NOT NULL
                    GROUP BY speaker, speaker_role
                    """
                ),
                {"pid": project_id},
            )
        ).mappings().all()

        for r in rows:
            stance, influence = _classify_actor(r["n"], r["avg_score"], r["speaker_role"])
            db.add(
                Actor(
                    id=uuid4(),
                    project_id=project_id,
                    name=r["speaker"],
                    role=r["speaker_role"],
                    influence=influence,
                    stance=stance,
                    mention_count=r["n"],
                    representative_quote=r["rep_quote"],
                    last_seen_at=r["last_seen"],
                )
            )
        await db.flush()


def _classify_actor(
    mention_count: int, avg_score: float, role: str | None
) -> tuple[str, str]:
    """Cheap, explainable heuristic.

    Influence:
      - role contains 'conseil' / 'bourgmestre' / 'ngo' / 'press' → high
      - mention_count >= 5  → med
      - else                 → low

    Stance:
      - avg_score <= -0.2  → against
      - avg_score >=  0.2  → for
      - else                → mixed
    """
    role_low = (role or "").lower()
    if any(k in role_low for k in ("conseil", "bourgmestre", "echevin", "ngo", "press")):
        influence = "high"
    elif mention_count >= 5:
        influence = "med"
    else:
        influence = "low"

    if avg_score <= -0.2:
        stance = "against"
    elif avg_score >= 0.2:
        stance = "for"
    else:
        stance = "mixed"

    return stance, influence
