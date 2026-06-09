"""Source adapter base class.

Adding a new source is one new file + one entry in `services.sources.ALL_ADAPTERS`.
The orchestrator doesn't care how the adapter works internally — it only sees
the async generator of `FetchedDocument` objects.

Conventions:
- Adapters MUST be cancellable cleanly (no blocking work inside the async
  body — use httpx.AsyncClient, never requests).
- Adapters SHOULD yield as documents come in, not buffer everything.
- Adapters MUST be deterministic for the same `(project, lookback_days)` pair.
  Use the source's stable identifiers (article URL, council session ID) — not
  scrape-time wall-clock — when computing `source_url`.
"""

from __future__ import annotations

import abc
from collections.abc import AsyncIterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal


@dataclass
class FetchedDocument:
    """One document yielded by an adapter."""

    source_kind: Literal["council", "inquiry", "press", "social"]
    source_name: str                       # "Le Soir" | "Bruzz" | "Conseil communal Bxl-Ville" | "X"
    source_url: str
    title: str | None
    body: str                              # the text we'll run NLP on
    author: str | None
    published_at: datetime | None
    language_hint: str | None = None       # 'fr' | 'nl' | 'en' if the source tells us
    extra: dict = field(default_factory=dict)


@dataclass
class ProjectSpec:
    """What an adapter receives. Decoupled from the ORM so adapters never touch
    the DB directly — they're side-effect-free."""

    id: str
    name: str
    address: str
    commune: str | None
    keywords: list[str]
    lookback_days: int


class BaseSourceAdapter(abc.ABC):
    """All source adapters subclass this and implement `fetch()`."""

    #: Stable kind identifier — must match the SQL enum and `SourceKind`.
    kind: Literal["council", "inquiry", "press", "social"]
    #: Human-readable name — used in logs and the source breakdown UI.
    source_name: str

    @abc.abstractmethod
    async def fetch(self, project: ProjectSpec) -> AsyncIterator[FetchedDocument]:
        """Yield documents relevant to the project within the lookback window.

        Adapters are expected to filter on the project's name, address, and
        keywords. Final relevance scoring is done downstream by the NLP layer,
        so adapters can be permissive — false positives are cheap, false
        negatives are not.
        """
        # Subclasses must implement and yield. We yield-and-return here to
        # satisfy the AsyncIterator return type for the ABC stub.
        if False:
            yield  # pragma: no cover
