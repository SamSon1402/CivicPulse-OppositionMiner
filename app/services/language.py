"""Language detection. Cheap classification step that runs before every
LLM call so the prompt can carry the language hint.

We use `langdetect` (lightweight, no model download). For documents <40 chars
we trust the adapter's `language_hint` because langdetect is unreliable on
short text.
"""

from __future__ import annotations

from typing import Literal

import structlog
from langdetect import DetectorFactory, LangDetectException, detect


# Make langdetect deterministic across runs.
DetectorFactory.seed = 0

log = structlog.get_logger()

SUPPORTED: tuple[str, ...] = ("fr", "nl", "en")


def detect_language(
    text: str,
    hint: str | None = None,
) -> Literal["fr", "nl", "en"] | None:
    """Return the best-guess language code for the text.

    Hints win for short text. Falls back to 'fr' for ambiguous Belgian content
    (most of our corpus is FR).
    """
    text = text.strip()
    if len(text) < 40 and hint in SUPPORTED:
        return hint  # type: ignore[return-value]

    try:
        detected = detect(text)
    except LangDetectException:
        log.warning("language.detect_failed", chars=len(text))
        return hint if hint in SUPPORTED else None  # type: ignore[return-value]

    if detected in SUPPORTED:
        return detected  # type: ignore[return-value]

    # langdetect distinguishes "ca", "pt" etc. — for our corpus those are noise.
    return hint if hint in SUPPORTED else None  # type: ignore[return-value]
