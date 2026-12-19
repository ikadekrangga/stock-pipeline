-- Mart: ringkasan harga bulanan per saham.
-- Hanya bisa dijalankan oleh stocks owner setelah 01_stg_prices
-- Idempotancy dan aman jika dijalankan berulang

\set ON_ERROR_STOP on

CREATE MATERIALIZED VIEW IF NOT EXISTS market.monthly_prices AS
WITH monthly AS(
    SELECT
        symbol,
        ticker,
        CAST(date_trunc('month', trade_date) AS DATE)   AS month,
        MIN(trade_date)                                 AS first_trade_date,
        MAX(trade_date)                                 AS last_trade_date,
        (array_agg(open ORDER BY trade_date ASC))[1]    AS open,
        MAX(high)                                       AS high,
        MIN(low)                                        AS low,
        (array_agg(close ORDER BY trade_date DESC))[1]  AS close,
        SUM(volume)                                     AS volume,
        COUNT(*)                                        AS trading_days
    FROM market.stg_prices
    GROUP BY symbol, ticker, CAST(date_trunc('month', trade_date) AS DATE)
)
SELECT
    symbol,
    ticker,
    month,
    first_trade_date,
    last_trade_date,
    open,
    high,
    low,
    close,
    volume,
    trading_days,
    ROUND(close /LAG(close) OVER (PARTITION BY symbol ORDER BY month) -1, 8) AS monthly_return
FROM monthly
WITH DATA;

CREATE UNIQUE INDEX IF NOT EXISTS monthly_prices_symbol_month_uq
    ON market.monthly_prices (symbol,month);

COMMENT ON MATERIALIZED VIEW market.monthly_prices IS
    'Ringkasan bulanan per saham: open hari bursa pertama, close hari bursa terakhir, '
    'high/low ekstrem, total volume, dan return bulanan. Bulan berjalan bersifat '
    'sementara (month-to-date). Perbarui dengan REFRESH MATERIALIZED VIEW CONCURRENTLY.';

REVOKE INSERT, UPDATE, DELETE ON market.monthly_prices FROM stocks_app;

REFRESH MATERIALIZED VIEW CONCURRENTLY market.monthly_prices;
