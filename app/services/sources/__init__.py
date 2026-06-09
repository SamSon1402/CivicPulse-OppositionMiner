"""Source adapters.

Each module here implements one source kind by subclassing `BaseSourceAdapter`.
The orchestrator runs every registered adapter concurrently — adding a new
source is one new file + one entry in `ALL_ADAPTERS`.
"""

from app.services.sources.base import BaseSourceAdapter, FetchedDocument
from app.services.sources.council_minutes import CouncilMinutesAdapter
from app.services.sources.local_press import LocalPressAdapter
from app.services.sources.public_inquiry import PublicInquiryAdapter
from app.services.sources.social import SocialAdapter


ALL_ADAPTERS: list[type[BaseSourceAdapter]] = [
    CouncilMinutesAdapter,
    PublicInquiryAdapter,
    LocalPressAdapter,
    SocialAdapter,
]

__all__ = [
    "ALL_ADAPTERS",
    "BaseSourceAdapter",
    "FetchedDocument",
    "CouncilMinutesAdapter",
    "PublicInquiryAdapter",
    "LocalPressAdapter",
    "SocialAdapter",
]
