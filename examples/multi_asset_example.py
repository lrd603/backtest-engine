from pathlib import Path
import sys

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine import BacktestEngine
from metrics import calculate_metrics
from strategy import Action, BaseStrategy, Signal, StrategyContext


class EqualAllocationStrategy(BaseStrategy):
    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        symbols = sorted(data["symbol"].unique())
        weight = 0.95 / len(symbols)
        return [Signal(symbol, Action.TARGET, target_weight=weight) for symbol in symbols]


def run_example():
    dates = pd.date_range("2025-01-01", periods=6)
    rows = []
    for symbol, prices in {"ASSET_A": [10, 11, 12, 13, 14, 15],
                           "ASSET_B": [20, 19, 21, 20, 22, 23]}.items():
        rows.extend({"date": d, "symbol": symbol, "open": p, "high": p,
                     "low": p, "close": p, "volume": 100} for d, p in zip(dates, prices))
    data = pd.DataFrame(rows)
    engine = BacktestEngine(data, EqualAllocationStrategy(), 10_000)
    curve = engine.run()
    return curve, calculate_metrics(curve, 10_000, engine.turnover_records), engine


if __name__ == "__main__":
    curve, metrics, engine = run_example()
    print(metrics)
    print(f"trades={engine.trade_count}, positions={engine.portfolio.position_count}, final_equity={curve.iloc[-1]['equity']:.2f}")
