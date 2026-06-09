-- 001_initial_schema.sql
-- Schema for CivicPulse-OppositionMiner.
-- The append-only document store + derived tables (quotes, topic_counts,
-- actors, risk_scores) recomputed on every scan.

CREATE EXTENSION IF NOT EXISTS pgcrypto;


-- ───────────────────────────────────────────────────────────────────────────
-- projects: the developer's project — what we're monitoring discourse about.
-- ───────────────────────────────────────────────────────────────────────────
CREATE TABLE projects (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    name            TEXT NOT NULL,                  -- "Tour Pacheco-7"
    address         TEXT NOT NULL,
    commune         TEXT,                           -- derived from address
    storeys         INTEGER,
    gfa_m2          NUMERIC(10, 2),
    filing_window   TEXT,                           -- "2026-Q3"
    keywords        JSONB NOT NULL DEFAULT '[]'::jsonb,  -- alt names, addresses, dev IDs
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);


-- ───────────────────────────────────────────────────────────────────────────
-- scans: one row per scan run. Carries status, doc counts, latency.
-- ───────────────────────────────────────────────────────────────────────────
CREATE TABLE scans (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    lookback_days   INTEGER NOT NULL,
    status          TEXT NOT NULL DEFAULT 'pending',  -- 'pending' | 'running' | 'done' | 'failed'
    docs_fetched    INTEGER NOT NULL DEFAULT 0,
    docs_relevant   INTEGER NOT NULL DEFAULT 0,
    started_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    finished_at     TIMESTAMPTZ,
    error           TEXT
);

CREATE INDEX scans_project_idx ON scans (project_id, started_at DESC);


-- ───────────────────────────────────────────────────────────────────────────
-- documents: append-only store of every raw doc fetched by any adapter.
-- Source-deduped by (source_kind, source_url).
-- ───────────────────────────────────────────────────────────────────────────
CREATE TABLE documents (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    scan_id         UUID NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    source_kind     TEXT NOT NULL,                  -- 'council' | 'inquiry' | 'press' | 'social'
    source_name     TEXT NOT NULL,                  -- "Le Soir" | "Bruzz" | "X" | ...
    source_url      TEXT NOT NULL,
    title           TEXT,
    body            TEXT NOT NULL,
    author          TEXT,
    language        CHAR(2),                        -- 'fr' | 'nl' | 'en'
    published_at    TIMESTAMPTZ,
    fetched_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (source_kind, source_url)
);

CREATE INDEX documents_project_idx ON documents (project_id, published_at DESC);
CREATE INDEX documents_scan_idx ON documents (scan_id);


-- ───────────────────────────────────────────────────────────────────────────
-- quotes: NLP-extracted opinion-bearing statements, one per relevant doc.
-- Each quote is the verbatim text the developer should see.
-- ───────────────────────────────────────────────────────────────────────────
CREATE TABLE quotes (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    document_id     UUID NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    sentiment       TEXT NOT NULL,                  -- 'positive' | 'negative' | 'neutral'
    sentiment_score NUMERIC(4, 3) NOT NULL,         -- -1 .. +1
    quote_text      TEXT NOT NULL,
    speaker         TEXT,                           -- best-effort attribution
    speaker_role    TEXT,                           -- 'conseiller_communal' | 'journalist' | ...
    topics          JSONB NOT NULL DEFAULT '[]'::jsonb,  -- ['hauteur_excessive', 'patrimoine']
    language        CHAR(2),
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX quotes_project_idx ON quotes (project_id, created_at DESC);


-- ───────────────────────────────────────────────────────────────────────────
-- actors: aggregated view of recurring named entities (people + orgs)
-- ───────────────────────────────────────────────────────────────────────────
CREATE TABLE actors (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name            TEXT NOT NULL,
    role            TEXT,
    influence       TEXT NOT NULL,                  -- 'high' | 'med' | 'low'
    stance          TEXT NOT NULL,                  -- 'against' | 'for' | 'mixed' | 'unknown'
    mention_count   INTEGER NOT NULL DEFAULT 0,
    representative_quote TEXT,
    last_seen_at    TIMESTAMPTZ,
    UNIQUE (project_id, name)
);

CREATE INDEX actors_project_idx ON actors (project_id, influence);


-- ───────────────────────────────────────────────────────────────────────────
-- risk_scores: one row per (project, scan). Snapshot — never updated.
-- ───────────────────────────────────────────────────────────────────────────
CREATE TABLE risk_scores (
    id              UUID PRIMARY KEY DEFAULT gen_random_uuid(),
    project_id      UUID NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    scan_id         UUID NOT NULL REFERENCES scans(id) ON DELETE CASCADE,
    score           INTEGER NOT NULL,               -- 0..100
    band            TEXT NOT NULL,                  -- 'low' | 'moderate' | 'high'
    p_appeal_filed  NUMERIC(4, 3) NOT NULL,
    p_council_reject NUMERIC(4, 3) NOT NULL,
    drivers         JSONB NOT NULL DEFAULT '[]'::jsonb,
    computed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX risk_scores_project_idx ON risk_scores (project_id, computed_at DESC);
