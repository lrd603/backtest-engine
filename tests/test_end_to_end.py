import unittest

import pandas as pd

from data import DataFrameFeed, MarketEvent
from engine import BacktestEngine, Order, OrderGenerator
from engine.exceptions import InvalidOrderError
from execution import Fill, MarketExecution
from metrics import calculate_metrics
from portfolio import Portfolio
from strategy import Action, BaseStrategy, Signal, StrategyContext


def market_data() -> pd.DataFrame:
    rows = []
    for timestamp, a, b in zip(pd.date_range("2025-01-01", periods=2), [10, 12], [20, 18]):
        for symbol, price in (("A", a), ("B", b)):
            rows.append({"date": timestamp, "symbol": symbol, "open": price,
                         "high": price, "low": price, "close": price, "volume": 100})
    return pd.DataFrame(rows)


class OneShotTargetStrategy(BaseStrategy):
    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        if not context.positions:
            return [Signal("A", Action.TARGET, target_weight=.5),
                    Signal("B", Action.TARGET, target_weight=.5)]
        return [Signal("A", Action.HOLD), Signal("B", Action.HOLD)]


class EndToEndTests(unittest.TestCase):
    def test_complete_framework_pipeline(self):
        feed = DataFrameFeed(market_data())
        self.assertIsInstance(next(iter(feed)), MarketEvent)
        engine = BacktestEngine(feed, OneShotTargetStrategy(), 1_000)
        curve = engine.run()
        metrics = calculate_metrics(curve, 1_000, engine.turnover_records)

        self.assertEqual(len(engine.orders), 2)
        self.assertEqual(len(engine.fills), 2)
        self.assertTrue(all(isinstance(order, Order) for order in engine.orders))
        self.assertTrue(all(isinstance(fill, Fill) for fill in engine.fills))
        self.assertEqual(len(engine.portfolio.equity_history), 2)
        self.assertEqual(len(curve), 2)
        self.assertTrue({"return", "sharpe", "drawdown", "volatility", "turnover"}.issubset(metrics))

    def test_two_half_targets_succeed(self):
        portfolio = Portfolio(1_000)
        signals = [Signal("A", "TARGET", target_weight=.5),
                   Signal("B", "TARGET", target_weight=.5)]
        orders = OrderGenerator().generate(signals, portfolio, {"A": 10, "B": 20}, pd.Timestamp("2025-01-01"))
        self.assertEqual([(order.symbol, order.direction) for order in orders], [("A", "BUY"), ("B", "BUY")])

    def test_two_eighty_percent_targets_are_rejected(self):
        signals = [Signal("A", "TARGET", target_weight=.8),
                   Signal("B", "TARGET", target_weight=.8)]
        with self.assertRaises(InvalidOrderError):
            OrderGenerator().generate(signals, Portfolio(1_000), {"A": 10, "B": 20}, pd.Timestamp("2025-01-01"))

    def test_target_reduction_generates_sell(self):
        portfolio = Portfolio(1_000)
        portfolio.apply_fill(Fill("A", "BUY", 50, 10, 0, pd.Timestamp("2025-01-01")))
        order = OrderGenerator().generate(
            [Signal("A", "TARGET", target_weight=.2)], portfolio,
            {"A": 10}, pd.Timestamp("2025-01-02"),
        )[0]
        self.assertEqual((order.direction, order.quantity), ("SELL", 30))

    def test_target_increase_generates_buy(self):
        portfolio = Portfolio(1_000)
        portfolio.apply_fill(Fill("A", "BUY", 20, 10, 0, pd.Timestamp("2025-01-01")))
        order = OrderGenerator().generate(
            [Signal("A", "TARGET", target_weight=.5)], portfolio,
            {"A": 10}, pd.Timestamp("2025-01-02"),
        )[0]
        self.assertEqual((order.direction, order.quantity), ("BUY", 30))


if __name__ == "__main__":
    unittest.main()
