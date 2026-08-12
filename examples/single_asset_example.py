from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import BacktestEngine
from metrics import calculate_metrics
from strategy import Action, BaseStrategy, Signal, StrategyContext


class TrendStrategy(BaseStrategy):
    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        closes = data[data["symbol"] == "ASSET_A"]["close"]
        if len(closes) < 3:
            return Signal("ASSET_A", Action.HOLD)
        action = Action.BUY if closes.iloc[-1] > closes.iloc[-3] else Action.SELL
        return Signal("ASSET_A", Action.TARGET, target_weight=0.95 if action == Action.BUY else 0.0)


def run_example():
    dates = pd.date_range("2025-01-01", periods=8)
    close = [10, 11, 12, 11, 10, 11, 12, 13]
    data = pd.DataFrame({"date": dates, "symbol": "ASSET_A", "open": close,
                         "high": close, "low": close, "close": close, "volume": 100})
    engine = BacktestEngine(data, TrendStrategy(), 10_000)
    curve = engine.run()
    return curve, calculate_metrics(curve, 10_000, engine.turnover_records), engine


if __name__ == "__main__":
    curve, metrics, engine = run_example()
    print(metrics)
    print(f"trades={engine.trade_count}, final_equity={curve.iloc[-1]['equity']:.2f}")
