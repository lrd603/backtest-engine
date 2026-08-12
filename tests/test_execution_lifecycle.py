import unittest

import pandas as pd

from data import DataFrameFeed, MarketEvent
from engine import BacktestEngine, Order
from execution import (Fill, FixedSlippage, MarketExecution, MinimumCommission,
                       OrderStatus, PercentageSlippage)
from metrics import calculate_metrics, reconstruct_round_trips
from strategy import Action, BaseStrategy, Signal


def event(open_price=10, high=11, low=9, close=10, timestamp="2025-01-01"):
    frame = pd.DataFrame([{"date": pd.Timestamp(timestamp), "symbol": "A",
                           "open": open_price, "high": high, "low": low,
                           "close": close, "volume": 100}])
    return MarketEvent(pd.Timestamp(timestamp), frame, {"A": close}, lambda: frame)


class HoldStrategy(BaseStrategy):
    def generate_signal(self, data, context):
        return Signal("A", Action.HOLD)


class OverspendStrategy(BaseStrategy):
    def generate_signal(self, data, context):
        return Signal("A", Action.BUY, quantity=20)


class ExecutionLifecycleTests(unittest.TestCase):
    def setUp(self):
        self.timestamp = pd.Timestamp("2025-01-01")
        self.execution = MarketExecution()

    def test_market_fills_and_never_pends(self):
        result = self.execution.execute_result(Order("A", "BUY", 1, self.timestamp), event())
        self.assertEqual(result.status, OrderStatus.FILLED)
        self.assertEqual(len(result.fills), 1)

    def test_buy_limit_touched_and_pending(self):
        filled = self.execution.execute_result(Order("A", "BUY", 1, self.timestamp, "LIMIT", 9.5), event())
        pending = self.execution.execute_result(Order("A", "BUY", 1, self.timestamp, "LIMIT", 8), event())
        self.assertEqual((filled.status, filled.fills[0].price), (OrderStatus.FILLED, 9.5))
        self.assertEqual(pending.status, OrderStatus.PENDING)

    def test_sell_limit_touched_and_pending(self):
        filled = self.execution.execute_result(Order("A", "SELL", 1, self.timestamp, "LIMIT", 10.5), event())
        pending = self.execution.execute_result(Order("A", "SELL", 1, self.timestamp, "LIMIT", 12), event())
        self.assertEqual((filled.status, filled.fills[0].price), (OrderStatus.FILLED, 10.5))
        self.assertEqual(pending.status, OrderStatus.PENDING)

    def test_pending_limit_fills_on_later_bar(self):
        first = event(low=9, close=10, timestamp="2025-01-01")
        second = event(open_price=8, low=7, close=8, timestamp="2025-01-02")
        data = pd.concat([first.bars, second.bars], ignore_index=True)
        class LimitStrategy(BaseStrategy):
            def generate_signal(self, history, context):
                return Signal("A", Action.HOLD)
        class LimitGenerator:
            generated = False
            def generate(self, signals, portfolio, prices, timestamp):
                if self.generated:
                    return []
                self.generated = True
                return [Order("A", "BUY", 1, timestamp, "LIMIT", 8)]
        engine = BacktestEngine(DataFrameFeed(data), LimitStrategy(), 100)
        engine.order_generator = LimitGenerator()
        engine.run()
        self.assertEqual(len(engine.orders), 1)
        self.assertEqual(len(engine.fills), 1)
        self.assertEqual(engine.fills[0].timestamp, second.timestamp)
        self.assertEqual(engine.pending_orders, [])

    def test_rejected_cash_does_not_stop_backtest(self):
        engine = BacktestEngine(DataFrameFeed(event().bars), OverspendStrategy(), 100)
        curve = engine.run()
        self.assertEqual(len(curve), 1)
        self.assertEqual(len(engine.rejected_orders), 1)
        self.assertEqual(engine.portfolio.cash, 100)
        self.assertEqual(engine.portfolio.positions, {})

    def test_insufficient_position_rejected(self):
        class SellStrategy(BaseStrategy):
            def generate_signal(self, data, context):
                return Signal("A", Action.SELL, quantity=1)
        engine = BacktestEngine(DataFrameFeed(event().bars), SellStrategy(), 100)
        engine.run()
        self.assertEqual(len(engine.rejected_orders), 1)

    def test_slippage_models(self):
        self.assertEqual(PercentageSlippage(.01).apply("BUY", 100), 101)
        self.assertEqual(PercentageSlippage(.01).apply("SELL", 100), 99)
        self.assertEqual(FixedSlippage(1).apply("BUY", 100), 101)
        self.assertEqual(FixedSlippage(1).apply("SELL", 100), 99)

    def test_minimum_commission(self):
        self.assertEqual(MinimumCommission(.001, 5).commission(100, 1), 5)

    def test_result_supports_fill_list(self):
        result = self.execution.execute_result(Order("A", "BUY", 1, self.timestamp), event())
        self.assertIsInstance(result.fills, list)

    def test_round_trip_and_metrics(self):
        fills = [Fill("A", "BUY", 10, 10, 1, self.timestamp),
                 Fill("A", "SELL", 10, 12, 1, pd.Timestamp("2025-01-02"))]
        trips = reconstruct_round_trips(fills)
        self.assertEqual(len(trips), 1)
        self.assertEqual(trips[0].gross_pnl, 20)
        self.assertEqual(trips[0].net_pnl, 18)
        curve = pd.DataFrame({"equity": [100, 118]})
        metrics = calculate_metrics(curve, 100, round_trips=trips)
        self.assertEqual(metrics["win_rate"], 1)
        self.assertEqual(metrics["profit_factor"], 0)


if __name__ == "__main__":
    unittest.main()
