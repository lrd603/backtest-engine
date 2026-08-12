from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Callable, Iterator, Mapping

import pandas as pd


HistoryProvider = Callable[[], pd.DataFrame]


@dataclass(frozen=True)
class MarketEvent:
    timestamp: pd.Timestamp
    bars: pd.DataFrame
    prices: Mapping[str, float]
    history_provider: HistoryProvider = field(repr=False)

    @property
    def history(self) -> pd.DataFrame:
        """Return a shallow, copy-on-write history view for strategy consumption."""
        return self.history_provider()


class DataFeed(ABC):
    @abstractmethod
    def __iter__(self) -> Iterator[MarketEvent]:
        """Yield validated MarketEvent instances in chronological order."""
        raise NotImplementedError
