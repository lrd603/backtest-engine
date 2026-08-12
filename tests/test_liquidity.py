import unittest

import pandas as pd

from data import DataFrameFeed, MarketEvent
from engine import BacktestEngine, Order, TimeInForce
from execution import (FixedSlippage, MarketExecution, OrderStatus,
                       PendingOrderState, PercentageCommission,
                       VolumeParticipationModel)
from metrics import reconstruct_round_trips
from strategy import Action, BaseStrategy, Signal


def bar(timestamp="2025-01-01", open_price=10, high=11, low=9, close=10, volume=1000):
    values = {"date": pd.Timestamp(timestamp), "symbol": "A", "open": open_price,
              "high": high, "low": low, "close": close, "volume": volume}
    frame = pd.DataFrame([values])
    return MarketEvent(values["date"], frame, {"A": close}, lambda: frame)


class Hold(BaseStrategy):
    def generate_signal(self, data, context):
        return Signal("A", Action.HOLD)


class OneOrderGenerator:
    def __init__(self, order):
        self.order = order
        self.done = False

    def generate(self, signals, portfolio, prices, timestamp):
        if self.done:
            return []
        self.done = True
        return [self.order]


class LiquidityTests(unittest.TestCase):
    def setUp(self):
        self.timestamp = pd.Timestamp("2025-01-01")

    def execution(self, rate=.1, **kwargs):
        return MarketExecution(**kwargs).with_liquidity(VolumeParticipationModel(rate))

    def test_no_model_preserves_full_fill(self):
        result = MarketExecution().execute_result(Order("A", "BUY", 1000, self.timestamp), bar(volume=1))
        self.assertEqual(result.fills[0].quantity, 1000)
        self.assertEqual(result.status, OrderStatus.FILLED)

    def test_volume_participation_full_and_partial_market(self):
        execution = self.execution(.1)
        full = execution.execute_result(Order("A", "BUY", 100, self.timestamp), bar(volume=1000))
        partial = execution.execute_result(Order("A", "BUY", 1000, self.timestamp), bar(volume=3000))
        self.assertEqual((full.status, full.fills[0].quantity), (OrderStatus.FILLED, 100))
        self.assertEqual((partial.status, partial.fills[0].quantity), (OrderStatus.PENDING, 300))

    def test_limit_partial_and_untouched_does_not_consume_volume(self):
        execution = self.execution(.1)
        touched = execution.execute_result(Order("A", "BUY", 1000, self.timestamp, "LIMIT", 10), bar(volume=2000))
        untouched = execution.execute_result(Order("A", "BUY", 1000, self.timestamp, "LIMIT", 8), bar(volume=2000))
        self.assertEqual(touched.fills[0].quantity, 200)
        self.assertEqual(untouched.fills, [])
        self.assertEqual(untouched.status, OrderStatus.PENDING)

    def test_gtc_multi_bar_partial_fill_to_completion(self):
        rows = [bar("2025-01-01", volume=3000).bars,
                bar("2025-01-02", volume=4000).bars,
                bar("2025-01-03", volume=3000).bars]
        engine = BacktestEngine(DataFrameFeed(pd.concat(rows)), Hold(), 20_000,
                                execution=self.execution(.1))
        order = Order("A", "BUY", 1000, self.timestamp)
        engine.order_generator = OneOrderGenerator(order)
        engine.run()
        self.assertEqual([fill.quantity for fill in engine.fills], [300, 400, 300])
        self.assertEqual(engine.pending_orders, [])
        self.assertEqual(engine.portfolio.positions["A"].quantity, 1000)
        self.assertEqual(engine.execution_results[-1].status, OrderStatus.FILLED)
        self.assertEqual(len(engine.execution_results[-1].fills), 3)

    def test_ioc_partial_cancels_remaining(self):
        execution = self.execution(.1)
        order = Order("A", "BUY", 1000, self.timestamp, time_in_force=TimeInForce.IOC)
        result = execution.execute_result(order, bar(volume=2000))
        self.assertEqual(result.status, OrderStatus.CANCELLED)
        self.assertEqual(result.fills[0].quantity, 200)

    def test_ioc_unfilled_limit_cancels(self):
        order = Order("A", "BUY", 10, self.timestamp, "LIMIT", 8, TimeInForce.IOC)
        result = self.execution().execute_result(order, bar())
        self.assertEqual((result.status, result.fills), (OrderStatus.CANCELLED, []))

    def test_day_partial_is_cancelled_at_event_end(self):
        data = bar(volume=1000).bars
        engine = BacktestEngine(DataFrameFeed(data), Hold(), 10_000, execution=self.execution(.1))
        order = Order("A", "BUY", 500, self.timestamp, time_in_force=TimeInForce.DAY)
        engine.order_generator = OneOrderGenerator(order)
        engine.run()
        self.assertEqual(engine.fills[0].quantity, 100)
        self.assertEqual(engine.pending_orders, [])
        self.assertEqual(engine.cancelled_orders, [order])

    def test_day_remains_pending_within_same_day(self):
        rows = [bar("2025-01-01 09:30", volume=1000).bars,
                bar("2025-01-01 10:30", volume=1000).bars]
        engine = BacktestEngine(DataFrameFeed(pd.concat(rows)), Hold(), 10_000,
                                execution=self.execution(.1))
        order = Order("A", "BUY", 300, pd.Timestamp("2025-01-01 09:30"),
                      time_in_force=TimeInForce.DAY)
        engine.order_generator = OneOrderGenerator(order)
        engine.run()
        self.assertEqual([fill.quantity for fill in engine.fills], [100, 100])
        self.assertEqual(engine.cancelled_orders, [order])

    def test_missing_volume_rejected_only_with_model(self):
        market = bar()
        market.bars.loc[0, "volume"] = float("nan")
        order = Order("A", "BUY", 1, self.timestamp)
        self.assertEqual(self.execution().execute_result(order, market).status, OrderStatus.REJECTED)
        self.assertEqual(MarketExecution().execute_result(order, market).status, OrderStatus.FILLED)

    def test_commission_and_slippage_use_actual_partial_fill(self):
        execution = self.execution(.1, cost_model=PercentageCommission(.01),
                                   slippage_model=FixedSlippage(1))
        result = execution.execute_result(Order("A", "BUY", 1000, self.timestamp), bar(volume=1000))
        fill = result.fills[0]
        self.assertEqual((fill.quantity, fill.price, fill.commission), (100, 11, 11))

    def test_cancel_order_records_and_preserves_portfolio(self):
        engine = BacktestEngine(DataFrameFeed(bar().bars), Hold(), 100)
        order = Order("A", "BUY", 1, self.timestamp, "LIMIT", 8)
        state = PendingOrderState(order, 1)
        engine.pending_orders = [state]
        before = engine.portfolio.snapshot()
        self.assertTrue(engine.cancel_order(order))
        self.assertEqual(engine.cancelled_orders, [order])
        self.assertEqual(engine.portfolio.snapshot(), before)

    def test_round_trip_supports_partial_fills(self):
        from execution import Fill
        fills = [Fill("A", "BUY", q, 10, 1, pd.Timestamp(f"2025-01-0{i}"))
                 for i, q in enumerate((300, 400, 300), 1)]
        fills += [Fill("A", "SELL", 500, 12, 1, pd.Timestamp("2025-01-04")),
                  Fill("A", "SELL", 500, 12, 1, pd.Timestamp("2025-01-05"))]
        trip = reconstruct_round_trips(fills)[0]
        self.assertEqual((trip.quantity, trip.entry_price, trip.exit_price), (1000, 10, 12))
        self.assertEqual(trip.commission, 5)
        self.assertEqual(trip.net_pnl, 1995)


if __name__ == "__main__":
    unittest.main()
