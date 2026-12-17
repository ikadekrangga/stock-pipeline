-- Staging layer dimana membersihkan data raw yang nantinya harga akhirnya adalah harga yang sudah bersih.
-- satu baris per symbol per trade date.
-- Dijalankan sebagai stocks_owner
\set ON_ERROR_STOP on

CREATE OR REPLACE VIEW market.stg_prices AS
WITH ranked AS (
    SELECT
        r.*,
        ROW_NUMBER() OVER (
            PARTITION BY r.symbol, r.trade_date
            ORDER BY r.loaded_at DESC, r.ingested_at DESC
        ) AS row_num
    FROM market.raw_prices as r
)
SELECT
    symbol,
    split_part(symbol, '.', 1) AS ticker,
    trade_date,
    open,
    high,
    low,
    close,
    adj_close,
    CAST(volume AS BIGINT)  AS volume,
    COALESCE(dividends, 0)  AS dividends,
    COALESCE(stock_splits, 0)   AS stock_splits,
    source,
    run_id,
    loaded_at
FROM ranked
WHERE row_num = 1
    AND open > 0
    AND high > 0
    AND low > 0
    AND close > 0
    AND high >= GREATEST(open, close, low)
    AND low <= LEAST(open, close, high)
    AND volume >= 0;

COMMENT ON VIEW market.stg_prices IS
    'Harga harian bersih dari raw_prices: satu baris per symbol per trade_date, '
    'harga OHLC lengkap dan masuk akal, volume tidak negatif.';

-- View hanya untuk dibaca: cabut hak tulis yang ikut dari default privileges.
REVOKE INSERT, UPDATE, DELETE ON market.stg_prices FROM stocks_app;
