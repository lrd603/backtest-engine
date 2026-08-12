import tempfile
import unittest
from pathlib import Path

import pandas as pd

from data import DataFrameFeed, MarketEvent, load_market_data
from engine import BacktestEngine, Order, OrderGenerator
from engine.exceptions import InsufficientCashError, InvalidOrderError, InvalidSignalError
from execution import ExecutionError, Fill, MarketExecution, TradingCost
from examples.multi_asset_example import run_example as run_multi
from portfolio import Portfolio
from strategy import Action, BaseStrategy, Signal, StrategyContext


def frame(symbols=("A",), closes=((10, 11),)):
    rows = []
    dates = pd.date_range("2025-01-01", periods=len(closes[0]))
    for symbol, values in zip(symbols, closes):
        rows.extend({"date": date, "symbol": symbol, "open": price, "high": price,
                     "low": price, "close": price, "volume": 1}
                    for date, price in zip(dates, values))
    return pd.DataFrame(rows)


class HoldStrategy(BaseStrategy):
    def generate_signal(self, data, context):
        return Signal("A", Action.HOLD)


class CloseSignalStrategy(BaseStrategy):
    def generate_signal(self, data, context):
        if len(data) == 1:
            return Signal("A", Action.BUY, quantity=1)
        return Signal("A", Action.HOLD)


class FrameworkTests(unittest.TestCase):
    def setUp(self):
        self.timestamp = pd.Timestamp("2025-01-01")

    def market_event(self, prices=None):
        data = frame()
        return MarketEvent(
            timestamp=self.timestamp, bars=data.iloc[:1], prices=prices or {"A": 10},
            history_provider=lambda: data.iloc[:1].copy(deep=False),
        )

    def test_order_and_fill_are_different_types(self):
        order = Order("A", "BUY", 1, self.timestamp)
        fill = MarketExecution().execute(order, self.market_event())
        self.assertIsInstance(fill, Fill)
        self.assertNotIsInstance(fill, Order)
        self.assertFalse(hasattr(order, "commission"))

    def test_portfolio_rejects_order(self):
        with self.assertRaises(InvalidOrderError):
            Portfolio(100).apply_fill(Order("A", "BUY", 1, self.timestamp))

    def test_buy_quantity_increases_position(self):
        portfolio = Portfolio(100)
        order = OrderGenerator().generate([Signal("A", "BUY", quantity=2)], portfolio, {"A": 10}, self.timestamp)[0]
        portfolio.apply_fill(MarketExecution().execute(order, self.market_event()))
        self.assertEqual(portfolio.positions["A"].quantity, 2)

    def test_sell_quantity_reduces_position(self):
        portfolio = Portfolio(100)
        portfolio.apply_fill(Fill("A", "BUY", 5, 10, 0, self.timestamp))
        order = OrderGenerator().generate([Signal("A", "SELL", quantity=2)], portfolio, {"A": 10}, self.timestamp)[0]
        portfolio.apply_fill(MarketExecution().execute(order, self.market_event()))
        self.assertEqual(portfolio.positions["A"].quantity, 3)

    def test_target_higher_weight_buys(self):
        orders = OrderGenerator().generate([Signal("A", "TARGET", target_weight=.5)], Portfolio(100), {"A": 10}, self.timestamp)
        self.assertEqual((orders[0].direction, orders[0].quantity), ("BUY", 5))

    def test_target_lower_weight_sells(self):
        portfolio = Portfolio(100)
        portfolio.apply_fill(Fill("A", "BUY", 5, 10, 0, self.timestamp))
        orders = OrderGenerator().generate([Signal("A", "TARGET", target_weight=.2)], portfolio, {"A": 10}, self.timestamp)
        self.assertEqual((orders[0].direction, orders[0].quantity), ("SELL", 3))

    def test_signal_combinations_are_validated(self):
        with self.assertRaises(InvalidSignalError):
            Signal("A", "BUY", quantity=1, target_weight=.5)
        with self.assertRaises(InvalidSignalError):
            Signal("A", "BUY", target_weight=.5)
        with self.assertRaises(InvalidSignalError):
            Signal("A", "SELL", target_weight=.5)
        with self.assertRaises(InvalidSignalError):
            Signal("A", "HOLD", quantity=1)
        with self.assertRaises(InvalidSignalError):
            Signal("A", "TARGET", quantity=1)

    def test_commission_is_created_by_execution(self):
        order = Order("A", "BUY", 2, self.timestamp)
        fill = MarketExecution(TradingCost(.01)).execute(order, self.market_event())
        self.assertEqual(fill.commission, .2)

    def test_limit_order_is_explicitly_unsupported(self):
        order = Order("A", "BUY", 1, self.timestamp, order_type="LIMIT", price=9)
        self.assertIsNone(MarketExecution().execute(order, self.market_event()))

    def test_execution_error_does_not_pollute_portfolio(self):
        portfolio = Portfolio(100)
        before = portfolio.snapshot()
        result = MarketExecution().execute_result(
            Order("MISSING", "BUY", 1, self.timestamp), self.market_event()
        )
        self.assertEqual(result.status.value, "REJECTED")
        self.assertEqual(portfolio.snapshot(), before)

    def test_single_asset_csv_without_symbol_runs(self):
        path = Path(tempfile.gettempdir()) / "backtest_single_asset_validation.csv"
        raw = frame().drop(columns="symbol")
        raw.to_csv(path, index=False)
        data = load_market_data(path)
        curve = BacktestEngine(DataFrameFeed(data), HoldStrategy(), 100).run()
        self.assertEqual(len(curve), 2)

    def test_multi_asset_runs(self):
        curve, _, engine = run_multi()
        self.assertEqual(len(curve), 6)
        self.assertEqual(engine.portfolio.position_count, 2)

    def test_target_weights_over_one_rejected(self):
        signals = [Signal("A", "TARGET", target_weight=.6), Signal("B", "TARGET", target_weight=.5)]
        with self.assertRaises(ValueError):
            OrderGenerator().generate(signals, Portfolio(100), {"A": 10, "B": 10}, self.timestamp)

    def test_insufficient_cash_does_not_partially_update_portfolio(self):
        class OverspendStrategy(BaseStrategy):
            def generate_signal(self, data, context):
                return [Signal("A", "BUY", quantity=5), Signal("B", "BUY", quantity=6)]

        data = frame(("A", "B"), ((10,), (10,)))
        engine = BacktestEngine(DataFrameFeed(data), OverspendStrategy(), 100)
        engine.run()
        self.assertEqual(len(engine.rejected_orders), 1)
        self.assertEqual(engine.portfolio.positions["A"].quantity, 5)
        self.assertEqual(len(engine.fills), 1)

    def test_total_equity_is_cash_plus_portfolio_value(self):
        portfolio = Portfolio(100)
        portfolio.apply_fill(Fill("A", "BUY", 2, 10, 0, self.timestamp))
        self.assertEqual(portfolio.portfolio_value({"A": 12}), 24)
        self.assertEqual(portfolio.total_equity({"A": 12}), portfolio.cash + 24)

    def test_data_feed_outputs_market_events(self):
        events = list(DataFrameFeed(frame()))
        self.assertTrue(all(isinstance(event, MarketEvent) for event in events))
        self.assertEqual(len(events[1].history), 2)

    def test_market_event_fields_and_history_are_isolated(self):
        feed = DataFrameFeed(frame())
        events = list(feed)
        event = events[-1]
        self.assertEqual(event.timestamp, pd.Timestamp("2025-01-02"))
        self.assertEqual(set(event.bars.columns), {"date", "symbol", "open", "high", "low", "close", "volume"})
        self.assertEqual(event.prices["A"], 11)
        history = event.history
        self.assertEqual(history["close"].tolist(), [10, 11])
        history.loc[0, "close"] = 999
        self.assertEqual(feed.data.loc[0, "close"], 10)
        self.assertEqual(event.history.loc[0, "close"], 10)

    def test_portfolio_snapshot_restores_cash_positions_and_not_history(self):
        portfolio = Portfolio(100)
        portfolio.record(self.timestamp, {})
        snapshot = portfolio.snapshot()
        portfolio.apply_fill(Fill("A", "BUY", 2, 10, 0, self.timestamp))
        portfolio.restore(snapshot)
        self.assertEqual(portfolio.cash, 100)
        self.assertEqual(portfolio.positions, {})
        self.assertEqual(len(portfolio.equity_history), 1)

    def test_strategy_context_does_not_expose_portfolio(self):
        context = StrategyContext(self.timestamp, 100, 100, {}, {"A": 10})
        self.assertFalse(hasattr(context, "portfolio"))

    def test_close_signal_executes_at_same_close(self):
        engine = BacktestEngine(DataFrameFeed(frame()), CloseSignalStrategy(), 100)
        engine.run()
        self.assertEqual(engine.fills[0].price, 10)
        self.assertEqual(engine.fills[0].timestamp, self.timestamp)
        self.assertIsInstance(engine.orders[0], Order)
        self.assertIsInstance(engine.fills[0], Fill)


if __name__ == "__main__":
    unittest.main()
