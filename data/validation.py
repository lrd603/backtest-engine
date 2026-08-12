from __future__ import annotations

import pandas as pd

from engine.exceptions import InvalidMarketDataError


STANDARD_COLUMNS = ["date", "symbol", "open", "high", "low", "close", "volume"]
NUMERIC_COLUMNS = ["open", "high", "low", "close", "volume"]


def validate_market_data(data: pd.DataFrame) -> pd.DataFrame:
    """Return canonical, validated OHLCV market data."""
    if data is None or data.empty:
        raise InvalidMarketDataError("market data cannot be empty")
    missing = [column for column in STANDARD_COLUMNS if column not in data.columns]
    if missing:
        raise InvalidMarketDataError(f"market data missing columns: {missing}")
    frame = data[STANDARD_COLUMNS].copy()
    frame["date"] = pd.to_datetime(frame["date"], errors="coerce")
    frame["symbol"] = frame["symbol"].astype(str).str.strip()
    for column in NUMERIC_COLUMNS:
        frame[column] = pd.to_numeric(frame[column], errors="coerce")
    frame = frame.dropna(subset=STANDARD_COLUMNS)
    if frame.empty:
        raise InvalidMarketDataError("market data has no valid rows")
    return frame.sort_values(["date", "symbol"]).reset_index(drop=True)
