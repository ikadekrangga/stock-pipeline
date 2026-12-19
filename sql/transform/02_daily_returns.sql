-- Mart: return harian per saham, dihitung dari stg_prices dengan LAG().
-- Jalankan sebagai stocks_owner setelah 01_stg_prices.sql. Aman dijalankan berulang.
\set ON_ERROR_STOP on

CREATE OR REPLACE VIEW market.daily_returns AS
WITH priced AS (
    SELECT
        symbol,
        ticker,
        trade_date,
        close,
        dividends,
        stock_splits,
        LAG(trade_date) OVER w AS prev_trade_date,
        LAG(close)      OVER w AS prev_close
    FROM market.stg_prices
    WINDOW w AS (PARTITION BY symbol ORDER BY trade_date)
)
SELECT
    symbol,
    ticker,
    trade_date,
    close,
    prev_trade_date,
    prev_close,
    trade_date - prev_trade_date AS days_since_prev,
    ROUND(close / prev_close - 1, 8) AS price_return,
    ROUND(
        (close + dividends)
        / (prev_close / CASE WHEN stock_splits > 0 THEN stock_splits ELSE 1 END)
        - 1,
        8
    ) AS total_return
FROM priced;

COMMENT ON VIEW market.daily_returns IS
    'Return harian per saham. price_return dari harga penutupan mentah; '
    'total_return ikut menghitung dividen dan stock split pada tanggal itu. '
    'Baris pertama tiap saham tidak punya return (NULL).';

REVOKE INSERT, UPDATE, DELETE ON market.daily_returns FROM stocks_app;
