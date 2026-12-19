# Stock Pipeline

A small data pipeline that collects daily stock prices from the Indonesia Stock
Exchange (IDX), loads them into PostgreSQL, and transforms them with SQL.

I'm building this project to learn data engineering from the ground up:
Linux, Docker, Python, SQL, and scheduling a pipeline that runs on its own.

## Status

Work in progress. The development server and tooling are set up.
Next step: extracting daily price data with Python.

## Planned pipeline

```
Stock price API  ->  Python (extract)  ->  raw files
                                              |
                                              v
                                 PostgreSQL in Docker (load)
                                              |
                                              v
                              SQL transforms (clean tables, metrics)
                                              |
                                              v
                               scheduled to run every trading day
```

## Tech stack

- Ubuntu Server 26.04 LTS (running in a VM)
- Python 3.14, managed with [uv](https://docs.astral.sh/uv/)
- Docker
- PostgreSQL (planned)
- ruff and pre-commit for code quality
- Git and GitHub, with a branch + pull request workflow

## Project structure

```
.
├── config/      # pipeline settings (e.g. list of tickers)
├── docs/        # notes and documentation
├── src
|   |-stock_pipeline/    # Python code
├── scripts/     # bash scripts to run the pipeline
├── sql/
│   ├── schema/      # table and role definitions
│   ├── transform/   # SQL transformations
│   └── quality/     # data quality checks
└── tests/       # unit tests
```

## Setup

Requirements: Linux, [uv](https://docs.astral.sh/uv/), and Git.

```bash
git clone git@github.com:ikadekrangga/stock-pipeline.git
cd stock-pipeline
uv sync
uv run pre-commit install
```

`uv sync` creates the virtual environment and installs the exact package versions
from `uv.lock`. `pre-commit install` sets up the checks that run before every commit.

## Docs

- [Server setup notes](docs/server-setup.md): how the Ubuntu server was set up
  and secured (SSH keys, firewall, automatic security updates)

## Running tests

``` bash
uv run pytest
```
## Exit code

| Kode | Arti |
|---|---|
| `0` | Sukses, atau tanggal bukan hari bursa sehingga dilewati |
| `1` | Hari bursa, tetapi tidak ada data sama sekali untuk semua simbol |
| `2` | Cara pemakaian salah, misalnya format `--date` tidak valid |
| `3` | Sebagian simbol gagal setelah retry; data simbol yang berhasil tetap disimpan |

Error sementara (koneksi, timeout, rate limit, data kosong pada hari bursa) dicoba ulang hingga 4 kali dengan exponential backoff dan jitter. Menjalankan ulang tanggal yang sama aman karena penyimpanannya idempoten.

## Logging

Semua log ditulis ke stdout sebagai JSON Lines (satu objek JSON per baris). Setiap baris berisi `timestamp` (UTC), `level`, `logger`, `event`, dan `run_id`, ditambah field khusus event seperti `symbol`, `rows`, atau `exit_code`.

Atur level dengan opsi global `--log-level` (default `INFO`):

```bash
stock-pipeline --log-level WARNING extract --date 2026-12-02
```

Contoh membaca log dengan `jq`:

```bash
# Ringkasan setiap run
jq -c 'select(.event == "run_finished") | {run_id, exit_code, duration_ms}' extract.log

# Semua log dari satu run
jq -c 'select(.run_id == "<run_id>")' extract.log
```

Event utama: `run_started`, `non_trading_day_skipped`, `symbol_fetched`, `retry_scheduled`, `symbol_failed`, `no_price_data`, `parquet_saved`, `run_finished`, `run_crashed`. `run_id` di log sama dengan kolom `run_id` di file Parquet.

## Backfill

Isi raw layer untuk rentang tanggal. Hanya hari bursa (kalender XIDX) yang diambil:

```bash
stock-pipeline backfill --start 2026-11-01 --end 2026-11-30
```

- `--delay` (default `1.0`): jeda dalam detik antar tanggal, untuk membatasi laju request ke Yahoo.
- `--skip-existing`: lewati tanggal yang file Parquet-nya sudah ada; dipakai untuk melanjutkan backfill yang terputus. Tanpa opsi ini, tanggal yang sudah ada diambil ulang dan ditimpa (aman karena idempoten).
- Rentang maksimal 366 hari, `--end` tidak boleh di masa depan. Untuk backfill lebih panjang, jalankan per tahun.
- Satu backfill = satu `run_id`. Exit code: `0` semua tanggal sukses, `1` semua gagal, `3` campuran.

## Database lokal (PostgreSQL)

PostgreSQL 18 berjalan di Docker lewat `compose.yaml`. Data disimpan di named volume `stock-pipeline_pgdata`, jadi container bisa dihapus dan dibuat ulang tanpa kehilangan data.

```bash
cp .env.example .env          # lalu isi POSTGRES_PASSWORD (mis. hasil: openssl rand -hex 24)
chmod 600 .env
docker compose up -d          # jalankan
docker compose ps             # tunggu sampai (healthy)
docker compose exec postgres psql -U postgres -d stocks   # masuk psql
docker compose down           # hentikan; data tetap ada di volume
```

- Port hanya terbuka di `127.0.0.1:5432` (Docker melewati aturan ufw, jadi port tidak boleh dipublikasikan ke semua alamat).
- `POSTGRES_*` di `.env` hanya dipakai saat volume masih kosong. Mengubahnya setelah itu tidak mengubah database yang sudah ada.
- `docker compose down -v` ikut menghapus volume: **seluruh data hilang**.

### Konfigurasi koneksi aplikasi

Kode Python membaca koneksi database dari environment variable `DB_*`, atau dari `.env` kalau variabelnya tidak ada:

| Variabel | Default | Keterangan |
|---|---|---|
| `DB_HOST` | `127.0.0.1` | alamat server |
| `DB_PORT` | `5432` | port |
| `DB_NAME` | `stocks` | nama database |
| `DB_USER` | (wajib) | user yang dipakai aplikasi |
| `DB_PASSWORD` | (wajib) | password user tersebut |

Cek koneksi:

```bash
stock-pipeline db-check
```

Password tidak pernah dicetak ke log. Kalau password pernah ter-commit atau tercetak, ganti password-nya.

### Role database

Pengaturan role ada di `sql/000_roles.sql` (idempoten, dijalankan sebagai superuser):

```bash
docker compose exec -T postgres psql -U postgres -d stocks < sql/000_roles.sql
```

| Role | Dipakai oleh | Hak |
|---|---|---|
| `postgres` | administrasi manual | superuser |
| `stocks_owner` | file `sql/` (membuat dan mengubah tabel) | pemilik database `stocks` dan schema `market` |
| `stocks_app` | pipeline Python (`DB_USER`) | `SELECT`, `INSERT`, `UPDATE`, `DELETE` di tabel schema `market`; tidak bisa `DROP`, `ALTER`, `TRUNCATE`, atau `CREATE` |

Password tidak ada di skrip. Atur setelah skrip dijalankan, lalu simpan di `.env`:

```text
docker compose exec postgres psql -U postgres -d stocks
\password stocks_owner
\password stocks_app
```

Buat tabel (dijalankan sebagai `stocks_owner`, idempoten):

```bash
docker compose exec -T postgres psql -U stocks_owner -d stocks < sql/001_create_raw.sql
```

Struktur tabel dijelaskan di `docs/data-model.md`.

### Load ke PostgreSQL

Muat file Parquet raw layer ke `market.raw_prices` (sebagai `stocks_app`):

```bash
stock-pipeline load --date 2026-12-02   # satu tanggal (hari libur dilewati)
stock-pipeline load --all               # semua tanggal di data/raw
```

- Semua tanggal dimuat dalam satu transaksi: kalau satu gagal, tidak ada yang tersimpan.
- Setelah insert, jumlah baris di database dicocokkan dengan jumlah baris di file sebelum commit.
- Memuat tanggal yang sudah ada saat ini gagal (`UniqueViolation`) karena primary key `(symbol, trade_date)`.
- Load idempoten (upsert dengan `ON CONFLICT (symbol, trade_date) DO UPDATE`): menjalankan ulang tidak menambah baris. Nilai yang berbeda dari file diperbarui; baris yang sama persis tidak ditulis ulang.
- Kalau database berisi saham yang tidak ada di file untuk tanggal yang sama, load gagal (`LoadMismatchError`) dan tidak ada yang tersimpan.
- Setiap tanggal dimuat dalam transaksinya sendiri: semua baris tanggal itu tersimpan, atau tidak sama sekali. Kalau satu tanggal gagal, tanggal lain tetap tersimpan dan exit code `3`.

docker compose exec -T postgres psql -U stocks_owner -d stocks < sql/003_create_pipeline_runs.sql

### Riwayat run

Setiap perintah dicatat di `market.pipeline_runs` (status, waktu, jumlah baris). Contoh:

```sql
SELECT command, status, rows_written, started_at, finished_at - started_at AS duration
FROM market.pipeline_runs
ORDER BY started_at DESC
LIMIT 10;
```


### Transform

View analitik ada di `sql/transform/`, dijalankan sebagai `stocks_owner` sesuai urutan nomor file. Aman dijalankan ulang kapan saja:

```bash
docker compose exec -T postgres psql -U stocks_owner -d stocks < sql/transform/01_stg_prices.sql
```
docker compose exec -T postgres psql -U stocks_owner -d stocks < sql/transform/02_daily_returns.sql
docker compose exec -T postgres psql -U stocks_owner -d stocks < sql/transform/03_moving_averages.sql
docker compose exec -T postgres psql -U stocks_owner -d stocks < sql/transform/04_monthly_prices.sql
