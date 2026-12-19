# Model data

## market.raw_prices

Salinan raw layer di PostgreSQL. Isinya sama dengan file Parquet di `data/raw/`, tanpa pembersihan. Pembersihan dilakukan di lapisan staging.

- **Grain:** satu baris per `symbol` per `trade_date` (hari bursa).
- **Primary key:** `(symbol, trade_date)`.
- **Index tambahan:** `trade_date`, untuk query dan load per tanggal.
- **Pemilik:** `stocks_owner`. `stocks_app` hanya punya `SELECT`, `INSERT`, `UPDATE`, `DELETE`.
- **Dibuat oleh:** `sql/001_create_raw.sql`.

| Kolom | Tipe | Null | Keterangan |
|---|---|---|---|
| `symbol` | `TEXT` | tidak | kode saham, misalnya `BBCA.JK` |
| `trade_date` | `DATE` | tidak | tanggal perdagangan menurut bursa (WIB) |
| `open`, `high`, `low`, `close` | `NUMERIC(18,4)` | ya | harga mentah dalam Rupiah |
| `adj_close` | `NUMERIC(18,4)` | ya | harga penutupan disesuaikan dividen dan split (dari sumber) |
| `volume` | `BIGINT` | ya | jumlah lembar diperdagangkan |
| `dividends` | `NUMERIC(18,4)` | ya | dividen per lembar pada tanggal itu |
| `stock_splits` | `NUMERIC(10,4)` | ya | rasio split pada tanggal itu (0 = tidak ada) |
| `source` | `TEXT` | tidak | nama sumber data, misalnya `yfinance` |
| `run_id` | `UUID` | tidak | run extract yang menghasilkan baris ini |
| `ingested_at` | `TIMESTAMPTZ` | tidak | waktu data diambil dari sumber (UTC) |
| `loaded_at` | `TIMESTAMPTZ` | tidak | waktu baris terakhir ditulis ke database (default `now()`) |

### Keputusan desain

- Harga memakai `NUMERIC`, bukan `FLOAT`, karena `FLOAT` tidak bisa menyimpan pecahan desimal secara persis.
- `volume` memakai `BIGINT` karena volume harian bisa melebihi batas `INTEGER` (sekitar 2,1 miliar).
- Hanya kolom identitas dan asal-usul yang `NOT NULL`. Raw layer menyimpan apa adanya dari sumber, termasuk nilai kosong.
- File `sql/` yang sudah dijalankan tidak diubah. Perubahan struktur ditulis di file baru bernomor berikutnya.

## market.pipeline_runs

Audit log: satu baris per eksekusi perintah `stock-pipeline` (extract, backfill, load, db-check). Dibuat oleh `sql/003_create_pipeline_runs.sql`.

| Kolom | Tipe | Keterangan |
|---|---|---|
| `run_id` | `UUID` (PK) | sama dengan `run_id` di log JSON, file Parquet, dan `raw_prices.run_id` |
| `command` | `TEXT` | `extract`, `backfill`, `load`, atau `db-check` |
| `status` | `TEXT` | `running`, lalu `success`, `partial`, `failed`, atau `crashed` |
| `params` | `JSONB` | argumen perintah |
| `hostname` | `TEXT` | mesin yang menjalankan run |
| `started_at`, `finished_at` | `TIMESTAMPTZ` | `finished_at` kosong selama `running` (dijaga CHECK) |
| `exit_code` | `INTEGER` | kosong kalau `crashed` |
| `rows_written` | `BIGINT` | baris yang ditulis (Parquet untuk extract/backfill, `raw_prices` untuk load) |
| `error` | `TEXT` | pesan exception untuk run `crashed` |

### Keputusan desain

- Pencatatan bersifat best-effort: kalau database tidak bisa dihubungi, pipeline tetap berjalan dan mencatat satu peringatan `run_record_failed`.
- Pencatatan memakai koneksi sendiri (autocommit), terpisah dari transaksi data, sehingga tetap tersimpan saat load di-rollback.
- `raw_prices.run_id` tidak dibuat foreign key ke tabel ini, karena run tanpa catatan (database mati, data lama) tetap harus bisa dimuat.
- Run yang mati mendadak (Ctrl+C, kill, VM mati) tertinggal berstatus `running`. Deteksi dengan `WHERE status = 'running' AND started_at < now() - interval '1 hour'`.


## market.stg_prices (view)

Staging layer: harga harian bersih dari `raw_prices`. Dibuat oleh `sql/transform/01_stg_prices.sql`. Semua perhitungan analitik membaca dari view ini, bukan dari `raw_prices`.

- **Grain:** satu baris per `symbol` per `trade_date`.
- **Deduplikasi:** `ROW_NUMBER()` per `(symbol, trade_date)`, versi dengan `loaded_at` (lalu `ingested_at`) terbaru yang dipakai.
- **Aturan kualitas** (baris yang melanggar tidak muncul di view, tetapi tetap ada di `raw_prices`):
  - `open`, `high`, `low`, `close` lebih dari 0 (sekaligus tidak `NULL`);
  - `high` ≥ `open`, `close`, `low` dan `low` ≤ `open`, `close`, `high`;
  - `volume` ≥ 0 (sekaligus tidak `NULL`).
- **Kolom tambahan:** `ticker` (simbol tanpa `.JK`). `dividends` dan `stock_splits` yang kosong diisi 0.
- **Hak akses:** `stocks_app` hanya `SELECT`.

## market.daily_returns (mart, view)

Return harian per saham, dihitung dari `market.stg_prices` dengan `LAG()`
per `symbol` berurutan `trade_date`.

| Kolom | Tipe | Keterangan |
|---|---|---|
| symbol, ticker | text | sama seperti stg_prices |
| trade_date | date | hari bursa |
| close | numeric | harga penutupan mentah |
| prev_trade_date | date | hari bursa sebelumnya (NULL untuk baris pertama) |
| prev_close | numeric | harga penutupan hari bursa sebelumnya |
| days_since_prev | integer | jarak kalender ke hari bursa sebelumnya; nilai besar menandakan celah data |
| price_return | numeric | `close / prev_close - 1`, 8 desimal |
| total_return | numeric | `(close + dividends) / (prev_close / split) - 1`, 8 desimal |

Catatan:
- Return disimpan sebagai pecahan (0.0123 = 1,23%).
- `adj_close` sengaja tidak dipakai karena Yahoo menyesuaikannya mundur
  setiap ada dividen/split baru, sehingga tidak konsisten antar waktu ingest.
- Bergantung pada `stg_prices`: jalankan `01_stg_prices.sql` sebelum file ini.

## market.moving_averages (mart, view)

Moving average harga penutupan per saham atas N hari bursa terakhir
(termasuk hari itu), dihitung dari `market.stg_prices` dengan window frame
`ROWS BETWEEN N-1 PRECEDING AND CURRENT ROW`.

| Kolom | Tipe | Keterangan |
|---|---|---|
| symbol, ticker | text | sama seperti stg_prices |
| trade_date | date | hari bursa |
| close | numeric | harga penutupan mentah |
| ma_7 | numeric | rata-rata 7 hari bursa, 4 desimal; NULL untuk 6 baris pertama tiap saham |
| ma_30 | numeric | rata-rata 30 hari bursa, 4 desimal; NULL untuk 29 baris pertama tiap saham |

Catatan:
- Memakai `ROWS` (hari bursa), bukan `RANGE` (hari kalender).
- Celah data membuat frame mencakup rentang waktu lebih panjang; cek
  `days_since_prev` di `daily_returns`.
- Dihitung dari harga mentah: setelah stock split, MA turun tajam sampai
  frame tidak lagi berisi harga sebelum split.

  ## market.monthly_prices (mart, materialized view)

Ringkasan OHLCV bulanan per saham dari `market.stg_prices`, disimpan fisik
dan diperbarui dengan `REFRESH MATERIALIZED VIEW CONCURRENTLY`
(menjalankan ulang `04_monthly_prices.sql` sudah termasuk refresh).

| Kolom | Tipe | Keterangan |
|---|---|---|
| symbol, ticker | text | sama seperti stg_prices |
| month | date | tanggal 1 bulan itu |
| first_trade_date, last_trade_date | date | hari bursa pertama dan terakhir di bulan itu |
| open | numeric | open hari bursa pertama |
| high, low | numeric | high tertinggi dan low terendah sebulan |
| close | numeric | close hari bursa terakhir |
| volume | bigint | total volume sebulan |
| trading_days | bigint | jumlah hari bursa yang ada datanya |
| monthly_return | numeric | `close / close bulan lalu - 1`, 8 desimal; NULL untuk bulan pertama |

Catatan:
- Unique index `(symbol, month)` wajib ada untuk refresh `CONCURRENTLY`.
- Hanya `stocks_owner` yang dapat me-refresh; `stocks_app` hanya membaca.
- Bulan berjalan bersifat month-to-date dan berubah di setiap refresh.
- Isi hanya sesegar refresh terakhir: jalankan setelah setiap load.
- Mengubah definisi query perlu `DROP MATERIALIZED VIEW` lalu dibuat ulang,
  karena `IF NOT EXISTS` tidak menimpa definisi lama.
