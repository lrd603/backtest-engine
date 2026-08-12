from __future__ import annotations

import pandas as pd

from strategy import Action, BaseStrategy, Signal, StrategyContext


class TargetWeightStrategy(BaseStrategy):
    """Example: continuously express one target portfolio weight."""

    def __init__(self, symbol: str, target_weight: float) -> None:
        self.symbol = symbol
        self.target_weight = target_weight

    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        return Signal(self.symbol, Action.TARGET, target_weight=self.target_weight)
