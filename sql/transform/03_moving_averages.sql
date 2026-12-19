-- Mart: rata-rata bergerak pada harga penutupan 7 dan 30 hari bursa.
-- Jalankan sebagai stocks_owner
\set ON_ERROR_STOP on

CREATE OR REPLACE VIEW market.moving_averages AS
SELECT
    symbol,
    ticker,
    trade_date,
    close,
    CASE WHEN COUNT(*) OVER w7 = 7
            THEN ROUND(AVG(close) OVER w7, 4)
        END AS ma_7,
    CASE WHEN COUNT(*) OVER w30 = 30
            THEN ROUND(AVG(close) OVER w30, 4)
        END AS ma_30
FROM market.stg_prices
WINDOW
    w7 AS (PARTITION BY symbol ORDER BY trade_date
        ROWS BETWEEN 6 PRECEDING AND CURRENT ROW),
    w30 AS (PARTITION BY symbol ORDER BY trade_date
        ROWS BETWEEN 29 PRECEDING AND CURRENT ROW);

COMMENT ON VIEW market.moving_averages IS
    'Moving average harga penutupan per saham atas 7 dan 30 hari bursa terakhir'
    '(Termasuk hari itu). NULL bila riwayat belum cukup panjang.';

REVOKE INSERT, UPDATE, DELETE ON market.moving_averages FROM stocks_app;
