import unittest

import pandas as pd

from data import DataFrameFeed
from engine import BacktestEngine, OrderGenerator
from engine.exceptions import InvalidOrderError
from execution import Fill
from metrics import calculate_metrics, reconstruct_round_trips
from portfolio import Portfolio
from risk import calculate_risk_analytics
from strategy import Action, BaseStrategy, Signal


TS = pd.Timestamp("2025-01-01")


def frame():
    return pd.DataFrame([{"date": TS, "symbol": "A", "open": 10, "high": 10,
                          "low": 10, "close": 10, "volume": 1000}])


class SellStrategy(BaseStrategy):
    def generate_signal(self, data, context):
        return Signal("A", Action.SELL, quantity=10)


class ShortLeverageTests(unittest.TestCase):
    def test_default_naked_sell_rejected(self):
        engine = BacktestEngine(DataFrameFeed(frame()), SellStrategy(), 100)
        engine.run()
        self.assertEqual(len(engine.rejected_orders), 1)
        self.assertEqual(engine.portfolio.positions, {})

    def test_short_sell_and_cover_accounting(self):
        portfolio = Portfolio(100, allow_short=True, max_gross_leverage=2)
        portfolio.apply_fills([Fill("A", "SELL", 10, 10, 0, TS)])
        self.assertEqual(portfolio.positions["A"].quantity, -10)
        self.assertEqual(portfolio.cash, 200)
        self.assertEqual(portfolio.portfolio_value({"A": 10}), -100)
        self.assertEqual(portfolio.total_equity({"A": 10}), 100)
        portfolio.apply_fills([Fill("A", "BUY", 10, 8, 0, TS)])
        self.assertEqual(portfolio.positions, {})
        self.assertEqual(portfolio.cash, 120)

    def test_exposure_semantics(self):
        risk = calculate_risk_analytics({"A": 15, "B": -5}, {"A": 10, "B": 10}, 100, 0)
        self.assertEqual(risk["long_exposure"], 1.5)
        self.assertEqual(risk["short_exposure"], .5)
        self.assertEqual(risk["gross_exposure"], 2)
        self.assertEqual(risk["net_exposure"], 1)

    def test_leverage_limit_and_atomic_rejection(self):
        portfolio = Portfolio(100, allow_short=True, max_gross_leverage=1)
        before = portfolio.snapshot()
        with self.assertRaises(InvalidOrderError):
            portfolio.apply_fills([Fill("A", "BUY", 8, 10, 0, TS),
                                   Fill("B", "SELL", 3, 10, 0, TS)])
        self.assertEqual(portfolio.snapshot(), before)

    def test_legal_two_x_leverage(self):
        portfolio = Portfolio(100, allow_short=True, max_gross_leverage=2)
        portfolio.apply_fills([Fill("A", "BUY", 15, 10, 0, TS),
                               Fill("B", "SELL", 5, 10, 0, TS)])
        self.assertEqual(portfolio.gross_leverage({"A": 10, "B": 10}), 2)

    def test_negative_target_account_rules(self):
        signal = Signal("A", "TARGET", target_weight=-.3)
        with self.assertRaises(InvalidOrderError):
            OrderGenerator().generate([signal], Portfolio(100), {"A": 10}, TS)
        orders = OrderGenerator().generate(
            [signal], Portfolio(100, allow_short=True, max_gross_leverage=1), {"A": 10}, TS
        )
        self.assertEqual((orders[0].direction, orders[0].quantity), ("SELL", 3))

    def test_long_short_targets_use_gross_limit(self):
        signals = [Signal("A", "TARGET", target_weight=.8),
                   Signal("B", "TARGET", target_weight=-.3)]
        portfolio = Portfolio(100, allow_short=True, max_gross_leverage=1.2)
        orders = OrderGenerator().generate(signals, portfolio, {"A": 10, "B": 10}, TS)
        self.assertEqual([(o.direction, o.quantity) for o in orders], [("SELL", 3), ("BUY", 8)])
        with self.assertRaises(InvalidOrderError):
            OrderGenerator().generate(signals, Portfolio(100, True, 1), {"A": 10, "B": 10}, TS)

    def test_short_round_trip_and_partial_fills(self):
        fills = [Fill("A", "SELL", 40, 10, 1, TS),
                 Fill("A", "SELL", 60, 10, 1, TS),
                 Fill("A", "BUY", 30, 8, 1, TS),
                 Fill("A", "BUY", 70, 8, 1, TS)]
        trip = reconstruct_round_trips(fills)[0]
        self.assertEqual(trip.side, "SHORT")
        self.assertEqual((trip.quantity, trip.gross_pnl, trip.commission, trip.net_pnl),
                         (100, 200, 4, 196))
        self.assertEqual(trip.return_pct, .196)

    def test_long_crosses_zero_into_short(self):
        fills = [Fill("A", "BUY", 100, 10, 0, TS),
                 Fill("A", "SELL", 150, 12, 0, TS),
                 Fill("A", "BUY", 50, 11, 0, TS)]
        trips = reconstruct_round_trips(fills)
        self.assertEqual([(trip.side, trip.quantity) for trip in trips], [("LONG", 100), ("SHORT", 50)])

    def test_short_crosses_zero_into_long(self):
        fills = [Fill("A", "SELL", 100, 10, 0, TS),
                 Fill("A", "BUY", 150, 8, 0, TS),
                 Fill("A", "SELL", 50, 9, 0, TS)]
        trips = reconstruct_round_trips(fills)
        self.assertEqual([(trip.side, trip.quantity) for trip in trips], [("SHORT", 100), ("LONG", 50)])

    def test_performance_counts_long_and_short(self):
        fills = [Fill("A", "BUY", 1, 10, 0, TS), Fill("A", "SELL", 1, 12, 0, TS),
                 Fill("B", "SELL", 1, 10, 0, TS), Fill("B", "BUY", 1, 11, 0, TS)]
        metrics = calculate_metrics(pd.DataFrame({"equity": [100, 101]}), 100, fills=fills)
        self.assertEqual(metrics["long_trade_count"], 1)
        self.assertEqual(metrics["short_trade_count"], 1)
        self.assertEqual(metrics["win_rate"], .5)
        self.assertEqual(metrics["profit_factor"], 2)


if __name__ == "__main__":
    unittest.main()
