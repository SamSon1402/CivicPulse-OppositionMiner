"""Local-press adapter.

Pulls FR + NL press via RSS:
- Le Soir (FR)
- La Capitale (FR)
- Bruzz (NL)
- BX1 (FR)

Production:
  1. `feedparser.parse(rss_url)` for each configured feed.
  2. Filter entries by `lookback_days` and by keyword match on
     `entry.title + entry.summary`.
  3. For positive matches, fetch the article HTML and parse with selectolax
     to get the body text. Yield one FetchedDocument per article.

Skeleton: returns a curated FR + NL fixture set.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timezone

import structlog

from app.services.sources.base import BaseSourceAdapter, FetchedDocument, ProjectSpec


log = structlog.get_logger()


class LocalPressAdapter(BaseSourceAdapter):
    kind = "press"
    source_name = "Local press (Le Soir / Bruzz / BX1 / La Capitale)"

    async def fetch(self, project: ProjectSpec) -> AsyncIterator[FetchedDocument]:
        log.info("local_press.fetch", project=project.name)

        if "pacheco" not in project.address.lower() and "pacheco" not in project.name.lower():
            return

        for f in _FIXTURES:
            yield f


_FIXTURES: list[FetchedDocument] = [
    FetchedDocument(
        source_kind="press",
        source_name="Le Soir",
        source_url="https://www.lesoir.be/bruxelles/2024-12-03/pacheco-mobilisation",
        title="Pachéco : la mobilisation s'organise",
        body=(
            "Les riverains du boulevard Pachéco dénoncent un projet de tour de 14 "
            "étages imposé sans concertation réelle. Ils craignent la création "
            "d'un précédent pour le pentagone bruxellois et annoncent une "
            "pétition qui a déjà recueilli plus de 5,000 signatures."
        ),
        author="Le Soir — rédaction Bruxelles",
        published_at=datetime(2024, 12, 3, tzinfo=timezone.utc),
        language_hint="fr",
    ),
    FetchedDocument(
        source_kind="press",
        source_name="Bruzz",
        source_url="https://www.bruzz.be/stadsnieuws/2024-12-08/buurtcomite-pacheco-roept-op",
        title="Buurtcomité Pachéco roept op tot verzet",
        body=(
            "Een toren van 14 verdiepingen in een beschermde wijk is "
            "onaanvaardbaar voor het buurtcomité. Zij zullen elke vergunning "
            "aanvechten tot bij de Raad van State."
        ),
        author="Bruzz — stadsredactie",
        published_at=datetime(2024, 12, 8, tzinfo=timezone.utc),
        language_hint="nl",
    ),
    FetchedDocument(
        source_kind="press",
        source_name="BX1",
        source_url="https://bx1.be/categories/news/2025-03-18-pacheco-revision",
        title="Pachéco-7 : le promoteur révise la hauteur",
        body=(
            "Le promoteur Cit Blaton SA annonce une révision du projet en "
            "concertation : la hauteur est passée de 16 à 14 étages, l'emprise "
            "au sol a été réduite de 12%. Le comité de quartier juge la "
            "révision insuffisante."
        ),
        author="BX1 — reportage",
        published_at=datetime(2025, 3, 18, tzinfo=timezone.utc),
        language_hint="fr",
    ),
    FetchedDocument(
        source_kind="press",
        source_name="La Capitale",
        source_url="https://www.lacapitale.be/bruxelles/2026-04-08/pacheco-7-retour-fronde",
        title="Pachéco-7 : le retour de la fronde",
        body=(
            "À l'approche du dépôt de permis, le comité de quartier relance la "
            "mobilisation et annonce un recours préventif au Conseil d'État. "
            "La pétition a franchi le cap des 8,400 signatures."
        ),
        author="La Capitale",
        published_at=datetime(2026, 4, 8, tzinfo=timezone.utc),
        language_hint="fr",
    ),
]
