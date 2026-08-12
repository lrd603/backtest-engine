from __future__ import annotations

from typing import Iterator

import pandas as pd

from data.base import DataFeed, MarketEvent
from data.validation import validate_market_data


class DataFrameFeed(DataFeed):
    """Adapts a validated DataFrame with lazy, shared historical slices."""

    def __init__(self, data: pd.DataFrame):
        self.data: pd.DataFrame = validate_market_data(data)

    def __iter__(self) -> Iterator[MarketEvent]:
        last_prices: dict[str, float] = {}
        for indices in self.data.groupby("date", sort=True).indices.values():
            start, stop = int(indices[0]), int(indices[-1]) + 1
            bars = self.data.iloc[start:stop].copy(deep=False)
            timestamp = self.data.iloc[start]["date"]
            last_prices.update(bars.set_index("symbol")["close"].astype(float).to_dict())

            def history_provider(end: int = stop, source: pd.DataFrame = self.data) -> pd.DataFrame:
                # Pandas copy-on-write isolates strategy mutation, while deep=False avoids
                # eagerly copying all historical columns for every market event.
                return source.iloc[:end].copy(deep=False)

            yield MarketEvent(
                timestamp=timestamp, bars=bars, prices=dict(last_prices),
                history_provider=history_provider,
            )
