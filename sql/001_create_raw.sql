-- Tabel raw layer di PostgreSQL: satu baris per saham per hari bursa.
-- Jalankan sebagai stocks_owner. Aman dijalankan berulang (idempoten).
\set ON_ERROR_STOP on

BEGIN;

CREATE TABLE IF NOT EXISTS market.raw_prices (
    symbol        TEXT           NOT NULL,
    trade_date    DATE           NOT NULL,
    open          NUMERIC(18, 4),
    high          NUMERIC(18, 4),
    low           NUMERIC(18, 4),
    close         NUMERIC(18, 4),
    adj_close     NUMERIC(18, 4),
    volume        BIGINT,
    dividends     NUMERIC(18, 4),
    stock_splits  NUMERIC(10, 4),
    source        TEXT           NOT NULL,
    run_id        UUID           NOT NULL,
    ingested_at   TIMESTAMPTZ    NOT NULL,
    loaded_at     TIMESTAMPTZ    NOT NULL DEFAULT now(),
    CONSTRAINT raw_prices_pkey PRIMARY KEY (symbol, trade_date)
);

CREATE INDEX IF NOT EXISTS raw_prices_trade_date_idx
    ON market.raw_prices (trade_date);

COMMENT ON TABLE market.raw_prices IS
    'Harga harian mentah dari sumber (belum dibersihkan). Satu baris per symbol per trade_date.';
COMMENT ON COLUMN market.raw_prices.trade_date IS
    'Tanggal perdagangan menurut waktu bursa (Asia/Jakarta).';
COMMENT ON COLUMN market.raw_prices.close IS
    'Harga penutupan mentah dalam Rupiah (tidak disesuaikan dividen/split).';
COMMENT ON COLUMN market.raw_prices.adj_close IS
    'Harga penutupan yang disesuaikan dividen dan split, dihitung oleh sumber.';
COMMENT ON COLUMN market.raw_prices.volume IS
    'Jumlah lembar saham yang diperdagangkan.';
COMMENT ON COLUMN market.raw_prices.run_id IS
    'run_id extract yang menghasilkan baris ini (sama dengan run_id di file Parquet dan log).';
COMMENT ON COLUMN market.raw_prices.ingested_at IS
    'Waktu data diambil dari sumber (UTC).';
COMMENT ON COLUMN market.raw_prices.loaded_at IS
    'Waktu baris ini terakhir ditulis ke database (UTC).';

COMMIT;
