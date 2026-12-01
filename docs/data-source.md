# Data Source Notes

Notes from exploring the data source before building the extract step.
The exploration notebook is `notebooks/01-explore-yfinance.ipynb`.

## Source

- Library: [yfinance](https://github.com/ranaroussi/yfinance), version 1.x
- Data comes from Yahoo Finance
- Tickers: 4-letter IDX code + `.JK` (e.g. `BBCA.JK`), listed in `config/tickers.toml`

**Important:** yfinance is an unofficial library. It is not affiliated with or
endorsed by Yahoo, it can break when Yahoo changes its site, and Yahoo's data
has its own terms of use. That's fine for a learning project, but a production
pipeline would use a licensed data provider. For this reason the extract step
should hide yfinance behind an interface, so the source can be swapped.

## Request used

```python
yf.Ticker("BBCA.JK").history(start=..., end=..., auto_adjust=False)
```

- `end` is **exclusive**. To get one day (e.g. 2026-12-01), use
  `start="2026-12-01", end="2026-12-02"`.

## Columns

| Column | Meaning | Type |
|---|---|---|
| Open, High, Low, Close | Prices in IDR, as traded | float |
| Adj Close | Close adjusted for dividends and splits | float |
| Volume | Number of shares traded (shares, not lots) | int |
| Dividends | Dividend per share on the ex-date, otherwise 0 | float |
| Stock Splits | Split ratio on the split date, otherwise 0 | float |

## Dates and time zone

- The index is timezone-aware, in **Asia/Jakarta** (the exchange time zone).
- The pipeline uses the **trade date** in Jakarta time, not the UTC date.
- Weekends and exchange holidays have **no rows at all**. They don't show up as empty rows.

## Raw vs adjusted prices

- With `auto_adjust=True` (the default), Open/High/Low/Close are adjusted and the
  `Adj Close` column is gone.
- Adjusted prices for past dates **change every time there is a new dividend or split**.

## Errors and missing data

- A date range with no trading days returns an **empty DataFrame**.
- An unknown ticker (e.g. `XXXX.JK`) prints an error message and returns an
  **empty DataFrame**, without raising an exception.
- This source can give an empty data if the requests is too large so retrying request might needed

## Decisions for the pipeline

1. Use `auto_adjust=False` and store the **raw prices**, plus `Adj Close`,
   `Dividends` and `Stock Splits`. Raw prices never change, so adjustments can be
   recalculated later in the transform step.
2. Store the trade date as a plain date in Jakarta time.
3. Treat an empty result as a problem to check, not as success. Use the exchange
   calendar (task 1.5) to tell a holiday apart from a missing ticker or a
   source problem (task 1.6).
4. Keep the number of requests low, since this is an unofficial source.
