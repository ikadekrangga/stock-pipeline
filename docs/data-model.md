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
