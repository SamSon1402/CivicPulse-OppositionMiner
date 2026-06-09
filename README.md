# CivicPulse-OppositionMiner

A multi-source civic-discourse miner that scores **opposition risk** for a Brussels real-estate project before it files. Pulls from council minutes, public-inquiry portals, local press (FR + NL + EN), and social — runs every quote through a multilingual NLP pipeline, attaches it to a source URL, and aggregates into a deterministic risk score.

This is the backend skeleton for the [demo UI](https://samson1402.github.io/) — built as a reference application for [Timper](https://timper.ai)'s Founding AI Engineer position.

---

## What this is

The three things [Timper](https://timper.ai)'s feasibility flow can't see today:

1. **Council politics.** Has the project come up in a Bruxelles-Capitale council session? Who voted how? Who promised what to which committee?
2. **Public-inquiry traffic.** How many réclamations were filed against analogous projects in this perimeter in the last 24 months?
3. **Press + social drift.** Le Soir, Bruzz, BX1, La Capitale, BRAL coalition publications, X mentions, neighborhood Facebook groups — all in FR + NL + EN.

For each, a developer wants: *will it get appealed, will the council reject it, who's leading the charge.* This service answers those three questions with a risk score, a ranked actor list, a topic cluster breakdown, and the source quotes — every one of which links back to its origin.

## What this is NOT

- **Not a sentiment dashboard.** A score with no provenance is unactionable. Every component of the score traces back to a quote with a source URL and a timestamp.
- **Not an LLM-only pipeline.** The LLM does what it's good at (multilingual classification + sentiment + entity extraction). The risk score itself is a deterministic function of structured signals — auditable, not synthesized.
- **Not a full crawler.** Source adapters are stubbed with realistic fixtures. The interface (`BaseSourceAdapter`) is the design; the four concrete adapters are scaffolding you'd flesh out with `httpx` + `selectolax` + the relevant API keys.

---

## Architecture

```
                ┌──── /v1/scans (POST) ────► triggers
                │
┌───────────────▼────────────────┐
│      ScanOrchestrator           │
│  asyncio.gather across adapters,│
│  per-adapter timeout + retries  │
└───────────────┬────────────────┘
                │
         ┌──────┴──────┬─────────────┬──────────────┐
         ▼             ▼             ▼              ▼
  Council Minutes  Public Inquiry  Local Press   Social
  (commune PDFs)   (openpermits)   (RSS+scrape)  (X+FB)

         └──────┬──────┴─────────────┴──────────────┘
                │
                ▼
        ┌──────────────────┐
        │  NLP pipeline    │  ← LLM (multilingual relevance + sentiment + NER)
        └─────────┬────────┘
                  │
                  ▼
      ┌─────────────────────┐
      │  RiskAggregator     │  ← deterministic, auditable
      └─────────┬───────────┘
                │
                ▼
    GET /v1/risk · /v1/feed · /v1/topics · /v1/actors
```

PostgreSQL is the canonical store: documents append-only, derived signals (quotes, topics, actors, risk scores) recomputed on every scan.

## Why this stack

- **Pluggable source adapters.** `BaseSourceAdapter` is an ABC with one method (`fetch(project) -> AsyncIterator[Document]`). Adding a new commune's council site is one new class, no churn elsewhere.
- **`asyncio.gather` + per-adapter timeout.** Adapters run concurrently; one slow source can't tank the scan. Cancellation is clean because every adapter is an async generator.
- **LLM for multilingual NLP, not for scoring.** FR + NL + EN sentiment with one model that does all three well beats three brittle classifiers. But the *score* is a deterministic function over the LLM's structured outputs — that's auditable.
- **No Celery / no Redis queue in the skeleton.** For scan-on-demand (which is the demo's pattern), `asyncio.gather` is enough. For scan-on-schedule (production), I'd add Redis + arq — sketched in the README, kept out of the code.

## Running it

```bash
cp .env.example .env
docker compose up -d
docker compose exec api psql $DATABASE_URL -f migrations/001_initial_schema.sql
docker compose exec api python -m app.seed
```

API on `http://localhost:8000`, OpenAPI docs at `/docs`.

## Example: register a project, run a scan, fetch the risk score

```bash
# 1) Register the project
curl -X POST http://localhost:8000/v1/projects \
  -H 'Content-Type: application/json' \
  -d '{
    "name": "Tour Pacheco-7",
    "address": "Bd Pachéco 32, 1000 Bruxelles",
    "storeys": 14,
    "gfa_m2": 8400,
    "filing_window": "2026-Q3"
  }'

# → returns {"id": "f8a3e9b1-…", ...}

# 2) Trigger a scan (asynchronous, returns immediately)
curl -X POST http://localhost:8000/v1/scans \
  -H 'Content-Type: application/json' \
  -d '{"project_id": "f8a3e9b1-…", "lookback_days": 1080}'

# → returns {"scan_id": "…", "status": "running"}

# 3) Poll the risk
curl http://localhost:8000/v1/risk/f8a3e9b1-…
```

Risk payload:

```json
{
  "project_id": "f8a3e9b1-…",
  "score": 78,
  "band": "high",
  "p_appeal_filed": 0.71,
  "p_council_reject": 0.34,
  "as_of": "2026-06-09T11:30:00Z",
  "drivers": [
    {"layer": "topic", "name": "Hauteur excessive", "weight": 0.31, "doc_count": 142},
    {"layer": "actor", "name": "BRAL + Inter-Environnement", "weight": 0.18, "influence": "high"},
    {"layer": "topic", "name": "Patrimoine", "weight": 0.16, "doc_count": 98}
  ]
}
```

---

## Design decisions worth flagging

**1. The adapter interface is the contract.** Every source — commune PDF, RSS feed, JSON API — implements `BaseSourceAdapter.fetch(project) -> AsyncIterator[Document]`. The orchestrator doesn't care how a source works internally. New source = new file under `services/sources/`, no other code changes.

**2. Documents are append-only; derivations are rebuilt.** `documents` is a write-once table. Quotes, topics, actors, and risk scores are recomputed end-to-end on every scan — divergence between two scans on the same input is a signal the rules changed, not the data. Audit-friendly.

**3. Every quote carries a `source_url` and a `published_at`.** No "the press is saying X" — only `Le Soir, 2024-12-03, https://…/article-id, "Les riverains dénoncent…"`. If the source is gone the day a regulator audits, that's the regulator's problem; the URL was correct when we cited it.

**4. The risk score is a function, not a prompt.** Look at `services/risk_aggregator.py` — it's about 80 lines of weighted addition over topic counts, actor influence tiers, and trend slope. The LLM-derived signals feed in, but the score itself is reproducible from the same inputs. A reviewer can trace any score back to its constituents.

**5. Language detection before LLM call.** `services/language.py` runs a fast per-document language detect; the LLM gets the detected language as a hint in the prompt. Cheaper and more accurate than letting Claude figure it out from context every time.

---

## What I'd build next (not in this skeleton)

- **arq + Redis for scheduled scans.** Daily refresh per active project, with backoff on flaky sources.
- **Per-source freshness SLA.** Surface "this scan saw council minutes from 6 weeks ago" as a warning, not a silent gap.
- **Diff view between scans.** When the score jumps 12 points overnight, the developer wants to know which quotes are new — not re-read the whole feed.
- **A small classifier head fine-tuned on Brussels council minutes.** The LLM is fine for cold-start; once we have ~2k labeled samples, distilling to a small model cuts cost-per-scan by ~20x. Standard pattern; just not yet justified at this volume.

---

Sam M · `samson1402@github` · Paris · `sameer.dev@protonmail.com`
