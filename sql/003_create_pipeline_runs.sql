-- Audit log: satu baris per eksekusi perintah stock-pipeline.
-- Jalankan sebagai stocks_owner. Aman dijalankan berulang (idempoten).
\set ON_ERROR_STOP on

BEGIN;

CREATE TABLE IF NOT EXISTS market.pipeline_runs (
    run_id        UUID         NOT NULL,
    command       TEXT         NOT NULL,
    status        TEXT         NOT NULL,
    params        JSONB        NOT NULL DEFAULT '{}'::jsonb,
    hostname      TEXT,
    started_at    TIMESTAMPTZ  NOT NULL,
    finished_at   TIMESTAMPTZ,
    exit_code     INTEGER,
    rows_written  BIGINT,
    error         TEXT,
    CONSTRAINT pipeline_runs_pkey PRIMARY KEY (run_id),
    CONSTRAINT pipeline_runs_status_check
        CHECK (status IN ('running', 'success', 'partial', 'failed', 'crashed')),
    CONSTRAINT pipeline_runs_finished_check
        CHECK ((status = 'running') = (finished_at IS NULL))
);

CREATE INDEX IF NOT EXISTS pipeline_runs_started_at_idx
    ON market.pipeline_runs (started_at DESC);

COMMENT ON TABLE market.pipeline_runs IS
    'Audit log: satu baris per eksekusi perintah stock-pipeline (extract, backfill, load, db-check).';
COMMENT ON COLUMN market.pipeline_runs.run_id IS
    'Sama dengan run_id di log JSON, file Parquet, dan raw_prices.run_id.';
COMMENT ON COLUMN market.pipeline_runs.status IS
    'running saat berjalan; lalu success, partial, failed, atau crashed.';
COMMENT ON COLUMN market.pipeline_runs.params IS
    'Argumen perintah, misalnya tanggal atau rentang tanggal.';
COMMENT ON COLUMN market.pipeline_runs.rows_written IS
    'Jumlah baris yang ditulis run ini (ke Parquet untuk extract/backfill, ke raw_prices untuk load).';

COMMIT;
