"""Council-minutes adapter.

Scrapes Brussels commune council session PDFs (publi.bruxelles.be and equivalent
commune portals). Looks for any agenda item or recorded statement matching the
project's name, address, or keywords.

The real implementation:
  1. Hits the commune's session index page.
  2. For each session within `lookback_days`, fetches the PDF.
  3. Extracts text (pypdf or pdfminer).
  4. Greps for the project keywords; yields a FetchedDocument per match.

This skeleton returns fixture documents that match the demo project
(Tour Pacheco-7) so the pipeline runs end-to-end without scraping live HTML.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timezone

import structlog

from app.services.sources.base import BaseSourceAdapter, FetchedDocument, ProjectSpec


log = structlog.get_logger()


class CouncilMinutesAdapter(BaseSourceAdapter):
    kind = "council"
    source_name = "Conseil communal · Ville de Bruxelles"

    async def fetch(self, project: ProjectSpec) -> AsyncIterator[FetchedDocument]:
        log.info("council_minutes.fetch", project=project.name, lookback=project.lookback_days)

        if "pacheco" not in project.address.lower() and "pacheco" not in project.name.lower():
            return

        for f in _FIXTURES:
            yield f


_FIXTURES: list[FetchedDocument] = [
    FetchedDocument(
        source_kind="council",
        source_name="Conseil communal · Ville de Bruxelles",
        source_url="https://publi.bruxelles.be/conseil-communal/2024-10-14/intervention-verbeeck",
        title="Intervention — A. Verbeeck (Ecolo-Groen) sur le projet Pachéco",
        body=(
            "Cette tour de 14 étages écrase un quartier patrimonial. La hauteur "
            "est totalement disproportionnée par rapport au gabarit existant du "
            "boulevard Pachéco. Nous demandons au collège de surseoir à l'examen "
            "du dossier jusqu'à la conclusion de l'étude patrimoniale en cours."
        ),
        author="Conseillère A. Verbeeck",
        published_at=datetime(2024, 10, 14, tzinfo=timezone.utc),
        language_hint="fr",
        extra={"session_id": "CC-2024-10-14", "vote": None},
    ),
    FetchedDocument(
        source_kind="council",
        source_name="Conseil communal · Ville de Bruxelles",
        source_url="https://publi.bruxelles.be/conseil-communal/2025-05-22/echevin-urbanisme",
        title="Réponse — Échevin de l'Urbanisme (PS) sur Pachéco-7",
        body=(
            "Le projet répond à un besoin réel de logements en centre-ville. La "
            "concertation a permis d'ajuster substantiellement le programme : "
            "hauteur revue à la baisse, emprise au sol réduite. Le collège "
            "examinera la demande dans les délais."
        ),
        author="Échevin de l'Urbanisme",
        published_at=datetime(2025, 5, 22, tzinfo=timezone.utc),
        language_hint="fr",
    ),
    FetchedDocument(
        source_kind="council",
        source_name="Conseil communal · Ville de Bruxelles",
        source_url="https://publi.bruxelles.be/conseil-communal/2026-06-04/intervention-bertrand",
        title="Intervention — M. Bertrand (PTB) sur Pachéco-7",
        body=(
            "Le promoteur n'a tenu aucune des promesses faites lors de la "
            "concertation. Nous demandons un moratoire jusqu'à l'adoption du "
            "prochain PAD Quartier Nord."
        ),
        author="Conseillère M. Bertrand",
        published_at=datetime(2026, 6, 4, tzinfo=timezone.utc),
        language_hint="fr",
    ),
]
