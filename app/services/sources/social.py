"""Social adapter — X and public Facebook groups.

Production:
- X: Bearer token + search/recent endpoint, filter by query and lang.
- Facebook: Graph API for public page posts (Pages with `Open Membership`).
  Closed groups are out-of-scope on purpose — even if scrapable, they're
  ethically borderline and legally fragile.

Both sources have rate limits — adapters MUST honor `Retry-After` headers
and back off. Skeleton skips that detail; production sketch in the README.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timezone

import structlog

from app.services.sources.base import BaseSourceAdapter, FetchedDocument, ProjectSpec


log = structlog.get_logger()


class SocialAdapter(BaseSourceAdapter):
    kind = "social"
    source_name = "Social (X + public Facebook)"

    async def fetch(self, project: ProjectSpec) -> AsyncIterator[FetchedDocument]:
        log.info("social.fetch", project=project.name)

        if "pacheco" not in project.address.lower() and "pacheco" not in project.name.lower():
            return

        for f in _FIXTURES:
            yield f


_FIXTURES: list[FetchedDocument] = [
    FetchedDocument(
        source_kind="social",
        source_name="X",
        source_url="https://x.com/PachecoNon/status/179223234234",
        title=None,
        body=(
            "14 étages au cœur du pentagone. C'est NON. Pétition à 8,400 "
            "signatures. RDV samedi devant l'Hôtel de Ville. #PachecoNon"
        ),
        author="@PachecoNon",
        published_at=datetime(2026, 5, 2, tzinfo=timezone.utc),
        language_hint="fr",
        extra={"followers": 4200, "reposts": 318},
    ),
    FetchedDocument(
        source_kind="social",
        source_name="Facebook · Sauvons le Pentagone",
        source_url="https://facebook.com/SauvonsLePentagone/posts/5132343",
        title=None,
        body=(
            "Le nouveau bourgmestre nous avait promis qu'il bloquerait ce projet. "
            "On attend des actes, pas des paroles."
        ),
        author="M. Dubois",
        published_at=datetime(2026, 5, 15, tzinfo=timezone.utc),
        language_hint="fr",
        extra={"reactions": 187, "comments": 42},
    ),
]
