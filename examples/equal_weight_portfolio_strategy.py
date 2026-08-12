from __future__ import annotations

import pandas as pd

from strategy import Action, BaseStrategy, Signal, StrategyContext


class EqualWeightPortfolioStrategy(BaseStrategy):
    """Example: target equal weights across symbols visible in the event."""

    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        symbols = sorted(context.prices)
        if not symbols:
            return None
        weight = 1.0 / len(symbols)
        return [Signal(symbol, Action.TARGET, target_weight=weight) for symbol in symbols]
