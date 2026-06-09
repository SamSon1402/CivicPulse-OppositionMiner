"""NLP pipeline.

For each `Document` produced by an adapter:
  1. Detect language (cheap pre-step).
  2. Ask the LLM, in one shot, for: (a) relevance (drop if false),
     (b) the strongest sentence as `quote_text`, (c) sentiment + score,
     (d) speaker + role (NER-light), (e) topics (one or more from the
     standard cluster vocabulary).
  3. Return a typed `NlpResult` for the orchestrator to persist as a Quote.

Concurrency is bounded by `settings.nlp_concurrency` — we use an asyncio
Semaphore so a 200-doc scan doesn't fan out 200 LLM calls.

The prompt template + the standard topic vocabulary live next to this file
in `prompts/nlp_system.txt`.
"""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

import structlog

from app.config import get_settings
from app.services.language import detect_language
from app.services.llm import LLMClient
from app.services.sources.base import FetchedDocument


log = structlog.get_logger()

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "nlp_system.txt"


@dataclass
class NlpResult:
    """Output of one NLP call. Maps 1:1 to a Quote row."""

    relevant: bool
    quote_text: str
    sentiment: Literal["positive", "negative", "neutral"]
    sentiment_score: float
    speaker: str | None
    speaker_role: str | None
    topics: list[str]
    language: Literal["fr", "nl", "en"] | None


class NlpProcessor:
    """Stateless wrapper around the LLM. One instance per scan."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.llm = LLMClient()
        self._system = PROMPT_PATH.read_text(encoding="utf-8")
        self._sem = asyncio.Semaphore(self.settings.nlp_concurrency)

    async def process(self, doc: FetchedDocument, project_name: str) -> NlpResult | None:
        """Run the NLP step on one document. Returns None if classification
        fails or the doc is judged irrelevant."""
        lang = detect_language(doc.body, hint=doc.language_hint)
        async with self._sem:
            try:
                result = await self._call(doc, project_name, lang)
            except Exception as e:
                log.warning("nlp.failed", source=doc.source_name, error=str(e))
                return None

        if not result.relevant:
            return None
        result.language = lang
        return result

    async def _call(
        self,
        doc: FetchedDocument,
        project_name: str,
        lang: str | None,
    ) -> NlpResult:
        user_msg = (
            f"<project>{project_name}</project>\n"
            f"<language_hint>{lang or 'unknown'}</language_hint>\n"
            f"<source>\n"
            f"  kind: {doc.source_kind}\n"
            f"  name: {doc.source_name}\n"
            f"  url: {doc.source_url}\n"
            f"  author: {doc.author or 'unknown'}\n"
            f"</source>\n"
            f"<body>{doc.body}</body>\n\n"
            "Return strict JSON per the schema in the system prompt. "
            "Do not include any text outside the JSON object."
        )
        resp = await self.llm.call(
            system=self._system,
            messages=[{"role": "user", "content": user_msg}],
            max_tokens=512,
            temperature=0.0,
        )
        text_blocks = [b["text"] for b in resp.content if b.get("type") == "text"]
        raw = "\n".join(text_blocks).strip()
        payload = _extract_json(raw)

        return NlpResult(
            relevant=bool(payload.get("relevant", True)),
            quote_text=payload["quote_text"],
            sentiment=payload["sentiment"],
            sentiment_score=float(payload["sentiment_score"]),
            speaker=payload.get("speaker") or doc.author,
            speaker_role=payload.get("speaker_role"),
            topics=list(payload.get("topics") or []),
            language=lang,  # type: ignore[arg-type]
        )


def _extract_json(raw: str) -> dict:
    """Tolerate ```json fences or bare JSON."""
    candidate = raw
    if "```json" in raw:
        candidate = raw.split("```json", 1)[1].split("```", 1)[0]
    elif "```" in raw:
        candidate = raw.split("```", 1)[1].split("```", 1)[0]
    start = candidate.find("{")
    end = candidate.rfind("}")
    if start == -1 or end == -1:
        raise ValueError("No JSON object found in NLP response.")
    return json.loads(candidate[start : end + 1])
