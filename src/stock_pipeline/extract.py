"""Mengambil harga semua simbol untuk satu tanggal"""

from datetime import date

import pandas as pd

from stock_pipeline.sources import PRICE_COLUMNS, PriceSource


def extract_prices(
    source: PriceSource, symbols: list[str], trade_date: date
) -> pd.DataFrame:
    """Mengambil harga harian semua simbol dan gabungkan dalam sekam PRICE_COLUMNS"""
    frames = []
    for symbol in symbols:
        df = source.fetch_daily_prices(symbol, trade_date)
        if not df.empty:
            frames.append(df)

    if not frames:
        return pd.DataFrame(columns=PRICE_COLUMNS)
    return pd.concat(frames, ignore_index=True)
