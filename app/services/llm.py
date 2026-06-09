"""LLM wrapper. Same pattern as the sibling repos so future shared-infra work
is a no-brainer.

Mock mode here returns deterministic NLP outputs (sentiment + topics + speaker)
keyed off keywords in the input document. Lets the pipeline run end-to-end
with zero token spend."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

import anthropic
import structlog

from app.config import get_settings


log = structlog.get_logger()


@dataclass
class LLMResponse:
    content: list[dict]
    stop_reason: str
    input_tokens: int
    output_tokens: int


class LLMClient:
    def __init__(self) -> None:
        self.settings = get_settings()
        if not self.settings.mock_mode:
            if not self.settings.anthropic_api_key:
                raise RuntimeError(
                    "ANTHROPIC_API_KEY is empty and MOCK_MODE is false — "
                    "set one or the other."
                )
            self._client = anthropic.AsyncAnthropic(api_key=self.settings.anthropic_api_key)
        else:
            self._client = None  # type: ignore[assignment]

    @property
    def model(self) -> str:
        return self.settings.anthropic_model

    async def call(
        self,
        *,
        system: str,
        messages: list[dict],
        max_tokens: int = 1024,
        temperature: float = 0.0,
    ) -> LLMResponse:
        if self.settings.mock_mode:
            return _mock_nlp_response(messages)

        kwargs: dict[str, Any] = {
            "model": self.model,
            "system": system,
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
        }
        resp = await self._client.messages.create(**kwargs)  # type: ignore[union-attr]
        return LLMResponse(
            content=[b.model_dump() for b in resp.content],
            stop_reason=resp.stop_reason or "end_turn",
            input_tokens=resp.usage.input_tokens,
            output_tokens=resp.usage.output_tokens,
        )


# ────────────────────────────────────────────────────────────────────────────
# Mock NLP. Heuristic over the doc body — returns a JSON blob the same shape
# the real NLP prompt asks for.
# ────────────────────────────────────────────────────────────────────────────


_TOPIC_PATTERNS: list[tuple[str, str]] = [
    (r"\b(14|hauteur|gabarit|écrase|toren|verdieping|hoogte|étage|storey)", "hauteur_excessive"),
    (r"\b(patrimoine|patrimonial|crms|heritage|monument|patrimoine)", "patrimoine"),
    (r"\b(concertation|consultation|réelle|enge|geen|sans)", "concertation_insuffisante"),
    (r"\b(mobilité|mobilit|parking|transit|parking|stationnement)", "mobilite"),
    (r"\b(recours|appel|conseil d'état|raad van state|aanvechten|legal)", "recours_juridique"),
    (r"\b(logement|wonen|housing|loger|logements|woningen)", "logement"),
    (r"\b(densification|densificatie|density)", "densification"),
    (r"\b(ombrage|schaduw|shadow|lumière|licht)", "ombrage"),
]

_NEG_PATTERNS = (
    r"\b(non|nee|no|écrase|disproportionn|inacceptable|aanvaardbaar|"
    r"contrevient|incompatible|denounc|opposition|moratoire|retrait|rejet)"
)
_POS_PATTERNS = (
    r"\b(répond|besoin|positif|positive|améliore|verbeter|good|"
    r"agree|favorable|in favor|en faveur)"
)


def _mock_nlp_response(messages: list[dict]) -> LLMResponse:
    body = ""
    for m in messages:
        if isinstance(m.get("content"), str):
            body += m["content"]

    body_low = body.lower()
    topics = [name for pat, name in _TOPIC_PATTERNS if re.search(pat, body_low)]
    if not topics:
        topics = ["autre"]

    neg = len(re.findall(_NEG_PATTERNS, body_low))
    pos = len(re.findall(_POS_PATTERNS, body_low))
    if neg > pos:
        sentiment = "negative"
        score = max(-1.0, -0.4 - 0.1 * (neg - pos))
    elif pos > neg:
        sentiment = "positive"
        score = min(1.0, 0.4 + 0.1 * (pos - neg))
    else:
        sentiment = "neutral"
        score = 0.0

    # Pull the most striking sentence as the quote.
    sentences = re.split(r"(?<=[.!?])\s+", body.strip())
    quote = next((s for s in sentences if 20 < len(s) < 280), body[:240])

    payload = {
        "relevant": True,
        "quote_text": quote.strip(),
        "sentiment": sentiment,
        "sentiment_score": round(score, 3),
        "speaker": None,
        "speaker_role": None,
        "topics": topics,
    }
    return LLMResponse(
        content=[{"type": "text", "text": json.dumps(payload)}],
        stop_reason="end_turn",
        input_tokens=350,
        output_tokens=80,
    )
