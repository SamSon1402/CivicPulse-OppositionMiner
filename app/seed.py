"""Seed: register the Tour Pacheco-7 sample project so the demo runs end-to-end.

After this runs, hit:
    curl -X POST http://localhost:8000/v1/scans \
         -H 'Content-Type: application/json' \
         -d '{"project_id": "<id printed below>", "lookback_days": 1080}'
"""

import asyncio
from uuid import uuid4

import structlog
from sqlalchemy import text

from app.database import db_context
from app.models.db import Project


log = structlog.get_logger()


PROJECT = {
    "id": uuid4(),
    "name": "Tour Pacheco-7",
    "address": "Bd Pachéco 32, 1000 Bruxelles",
    "commune": "Bruxelles-Ville",
    "storeys": 14,
    "gfa_m2": 8400,
    "filing_window": "2026-Q3",
    "keywords": ["Pacheco", "Pachéco-7", "Cit Blaton"],
}


async def seed() -> None:
    async with db_context() as db:
        # Wipe in dev so re-running is idempotent.
        await db.execute(text(
            "TRUNCATE projects, scans, documents, quotes, actors, risk_scores RESTART IDENTITY CASCADE"
        ))
        db.add(Project(**PROJECT))
        log.info("seed.complete", project_id=str(PROJECT["id"]))
        print(f"\n✓ Created project: {PROJECT['id']}\n")
        print("Next:")
        print(f"  curl -X POST http://localhost:8000/v1/scans \\")
        print(f"    -H 'Content-Type: application/json' \\")
        print(f"    -d '{{\"project_id\": \"{PROJECT['id']}\", \"lookback_days\": 1080}}'\n")


if __name__ == "__main__":
    asyncio.run(seed())
