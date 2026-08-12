from __future__ import annotations

import pandas as pd

from strategy import Action, BaseStrategy, Signal, StrategyContext


class MovingAverageStrategy(BaseStrategy):
    """Example: trade a fixed quantity from a moving-average comparison."""

    def __init__(self, symbol: str, short_window: int = 3,
                 long_window: int = 5, quantity: float = 1.0) -> None:
        if short_window <= 0 or long_window <= short_window:
            raise ValueError("windows must satisfy 0 < short_window < long_window")
        self.symbol = symbol
        self.short_window = short_window
        self.long_window = long_window
        self.quantity = quantity

    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        closes = data[data["symbol"] == self.symbol]["close"].astype(float)
        if len(closes) < self.long_window:
            return Signal(self.symbol, Action.HOLD)
        short_mean = closes.iloc[-self.short_window:].mean()
        long_mean = closes.iloc[-self.long_window:].mean()
        held = context.positions.get(self.symbol, 0.0)
        if short_mean > long_mean and held == 0:
            return Signal(self.symbol, Action.BUY, quantity=self.quantity)
        if short_mean < long_mean and held > 0:
            return Signal(self.symbol, Action.SELL, quantity=min(held, self.quantity))
        return Signal(self.symbol, Action.HOLD)
