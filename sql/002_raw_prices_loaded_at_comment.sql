-- Perjelas arti loaded_at setelah load memakai upsert (tugas 2.6).
-- Jalankan sebagai stocks_owner. Aman dijalankan berulang.
\set ON_ERROR_STOP on

COMMENT ON COLUMN market.raw_prices.loaded_at IS
    'Waktu isi baris ini terakhir berubah di database (UTC). Load ulang dengan data yang sama tidak mengubahnya.';
