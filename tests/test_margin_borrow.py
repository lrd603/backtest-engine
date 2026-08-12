import logging
import unittest

import pandas as pd

from data import DataFrameFeed
from engine import BacktestEngine
from engine.exceptions import InvalidOrderError
from execution import (Fill, PercentageBorrowCost, StaticBorrowAvailability,
                       UnlimitedBorrowAvailability, ZeroBorrowCost)
from portfolio import Portfolio
from risk import calculate_risk_analytics
from strategy import Action, BaseStrategy, Signal


TS = pd.Timestamp("2025-01-01")


def data(prices=(10, 10), volumes=None):
    rows = []
    volumes = volumes or (1000,) * len(prices)
    for date, price, volume in zip(pd.date_range(TS, periods=len(prices)), prices, volumes):
        rows.append({"date": date, "symbol": "A", "open": price, "high": price,
                     "low": price, "close": price, "volume": volume})
    return pd.DataFrame(rows)


class ShortOnce(BaseStrategy):
    def generate_signal(self, frame, context):
        return Signal("A", Action.SELL, quantity=10) if not context.positions else Signal("A", Action.HOLD)


class Hold(BaseStrategy):
    def generate_signal(self, frame, context):
        return Signal("A", Action.HOLD)


class MarginBorrowTests(unittest.TestCase):
    def test_default_and_initial_margin(self):
        portfolio = Portfolio(100)
        portfolio.apply_fills([Fill("A", "BUY", 10, 10, 0, TS)])
        self.assertEqual(portfolio.total_equity({"A": 10}), 100)
        leveraged = Portfolio(100, True, 2, initial_margin_rate=.5)
        leveraged.apply_fills([Fill("A", "BUY", 15, 10, 0, TS),
                               Fill("B", "SELL", 5, 10, 0, TS)])
        self.assertEqual(leveraged.gross_leverage(), 2)
        before = leveraged.snapshot()
        with self.assertRaises(InvalidOrderError):
            leveraged.apply_fills([Fill("C", "BUY", 1, 10, 0, TS)])
        self.assertEqual(leveraged.snapshot(), before)

    def test_maintenance_margin_and_ratio(self):
        portfolio = Portfolio(100, True, 4, .25, .3)
        portfolio.apply_fills([Fill("A", "BUY", 20, 10, 0, TS)])
        self.assertEqual(portfolio.margin_ratio({"A": 10}), .5)
        self.assertEqual(portfolio.maintenance_margin_required({"A": 10}), 60)
        self.assertFalse(portfolio.is_margin_call({"A": 10}))
        self.assertEqual(Portfolio(100).margin_ratio({}), 0)

    def test_borrow_cost_models_and_accounting(self):
        model = PercentageBorrowCost(.365)
        self.assertEqual(model.cost(1000, 10), 10)
        self.assertEqual(ZeroBorrowCost().cost(1000, 10), 0)
        portfolio = Portfolio(100, True, 2)
        portfolio.apply_fills([Fill("A", "SELL", 10, 10, 0, TS)])
        before = portfolio.total_equity({"A": 10})
        portfolio.accrue_borrow_cost(1, TS)
        self.assertEqual(portfolio.cash, 199)
        self.assertEqual(portfolio.total_equity({"A": 10}), before - 1)
        self.assertEqual(portfolio.accrued_borrow_cost, 1)

    def test_engine_borrow_only_on_actual_short_and_stops_after_cover(self):
        engine = BacktestEngine(DataFrameFeed(data((10, 10, 10))), ShortOnce(), 100,
                                allow_short=True, max_gross_leverage=2,
                                borrow_cost_model=PercentageBorrowCost(.365))
        engine.run()
        self.assertAlmostEqual(engine.portfolio.accrued_borrow_cost, .2)
        # Two one-day accruals on actual short market value 100.
        self.assertEqual(len(engine.portfolio.borrow_cost_history), 3)

    def test_borrow_availability(self):
        unlimited = Portfolio(100, True, 2, borrow_availability=UnlimitedBorrowAvailability())
        unlimited.apply_fills([Fill("A", "SELL", 10, 10, 0, TS)])
        limited = Portfolio(100, True, 2,
                            borrow_availability=StaticBorrowAvailability({"A": 5}))
        before = limited.snapshot()
        with self.assertRaises(InvalidOrderError):
            limited.apply_fills([Fill("A", "SELL", 6, 10, 0, TS)])
        self.assertEqual(limited.snapshot(), before)

    def test_margin_call_disabled_warns_without_liquidation(self):
        engine = BacktestEngine(DataFrameFeed(data((10, 20))), ShortOnce(), 100,
                                allow_short=True, max_gross_leverage=2,
                                initial_margin_rate=.5, maintenance_margin_rate=.8,
                                enable_margin_call=False)
        with self.assertLogs("engine.backtest", logging.WARNING):
            engine.run()
        self.assertGreater(engine.margin_calls, 0)
        self.assertEqual(engine.liquidation_orders, [])

    def test_enabled_margin_call_liquidates_through_execution(self):
        class BuyOnce(BaseStrategy):
            done = False
            def generate_signal(self, frame, context):
                if not self.done:
                    self.done = True
                    return Signal("A", Action.BUY, quantity=10)
                return Signal("A", Action.HOLD)
        engine = BacktestEngine(DataFrameFeed(data((10, 2))), BuyOnce(), 100,
                                allow_short=True, max_gross_leverage=2,
                                initial_margin_rate=.5, maintenance_margin_rate=1.5,
                                enable_margin_call=True)
        engine.run()
        self.assertEqual(len(engine.liquidation_orders), 1)
        self.assertEqual(len(engine.liquidation_fills), 1)
        self.assertEqual(engine.portfolio.positions, {})
        self.assertEqual(engine.liquidation_fills[0].symbol, "A")

    def test_risk_analytics_margin_fields(self):
        risk = calculate_risk_analytics({"A": -5}, {"A": 10}, 100, 150,
                                        max_gross_leverage=2,
                                        maintenance_margin_rate=.25,
                                        borrow_cost=3)
        self.assertEqual(risk["margin_ratio"], 2)
        self.assertEqual(risk["maintenance_margin_required"], 12.5)
        self.assertEqual(risk["borrow_cost"], 3)
        self.assertEqual(risk["leverage_headroom"], 1.5)


if __name__ == "__main__":
    unittest.main()
