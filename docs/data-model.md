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
