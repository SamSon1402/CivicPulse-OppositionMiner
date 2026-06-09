"""Public-inquiry adapter.

The Brussels-Capital region runs `openpermits.brussels`, exposing past
permit dossiers and their public-inquiry réclamations.

Production: hit the search endpoint with the project address, paginate over
dossiers in the perimeter, fetch the réclamation PDFs, OCR if needed.

Skeleton: returns one representative réclamation cluster for Tour Pacheco-7.
"""

from __future__ import annotations

from collections.abc import AsyncIterator
from datetime import datetime, timezone

import structlog

from app.services.sources.base import BaseSourceAdapter, FetchedDocument, ProjectSpec


log = structlog.get_logger()


class PublicInquiryAdapter(BaseSourceAdapter):
    kind = "inquiry"
    source_name = "Enquêtes publiques · openpermits.brussels"

    async def fetch(self, project: ProjectSpec) -> AsyncIterator[FetchedDocument]:
        log.info("public_inquiry.fetch", project=project.name)

        if "pacheco" not in project.address.lower() and "pacheco" not in project.name.lower():
            return

        for f in _FIXTURES:
            yield f


_FIXTURES: list[FetchedDocument] = [
    FetchedDocument(
        source_kind="inquiry",
        source_name="Enquête publique 2024/187",
        source_url="https://openpermits.brussels/dossier/2024-187/reclamation-collective",
        title="Réclamation collective — Buurtcomité Pachéco-Hoek (213 signatures)",
        body=(
            "Le projet contrevient au PPAS de la rue Royale Sainte-Marie et porte "
            "atteinte au paysage urbain protégé. La hauteur est incompatible avec "
            "le gabarit du boulevard. Nous demandons le retrait du dossier ou, à "
            "défaut, une réduction substantielle du programme."
        ),
        author="Buurtcomité Pachéco-Hoek (213 signatures)",
        published_at=datetime(2024, 11, 20, tzinfo=timezone.utc),
        language_hint="fr",
        extra={"signatures": 213, "dossier_id": "2024/187"},
    ),
    FetchedDocument(
        source_kind="inquiry",
        source_name="Enquête publique 2024/187",
        source_url="https://openpermits.brussels/dossier/2024-187/bral-position",
        title="Position paper — BRAL + Inter-Environnement Bruxelles",
        body=(
            "Even with the revised programme, the project remains incompatible "
            "with the densification objectives of the PRDD and with the area's "
            "heritage character. BRAL and IEB jointly request the rejection of "
            "the dossier or its conversion into a PPAS modification procedure."
        ),
        author="BRAL + Inter-Environnement Bruxelles",
        published_at=datetime(2025, 9, 12, tzinfo=timezone.utc),
        language_hint="en",
        extra={"signatories": ["BRAL", "IEB"]},
    ),
]
