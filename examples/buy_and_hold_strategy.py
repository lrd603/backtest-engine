from __future__ import annotations

import pandas as pd

from strategy import Action, BaseStrategy, Signal, StrategyContext


class BuyAndHoldStrategy(BaseStrategy):
    """Example: buy a fixed quantity once, then hold."""

    def __init__(self, symbol: str, quantity: float = 1.0) -> None:
        self.symbol = symbol
        self.quantity = quantity

    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        if context.positions.get(self.symbol, 0.0) == 0:
            return Signal(self.symbol, Action.BUY, quantity=self.quantity)
        return Signal(self.symbol, Action.HOLD)
