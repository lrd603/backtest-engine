import logging
import subprocess
import sys
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from config import load_config
from data import DataFrameFeed
from engine import BacktestEngine
from examples.buy_and_hold_strategy import BuyAndHoldStrategy
from examples.equal_weight_portfolio_strategy import EqualWeightPortfolioStrategy
from examples.moving_average_strategy import MovingAverageStrategy
from examples.target_weight_strategy import TargetWeightStrategy
from execution import Fill
from metrics import calculate_metrics
from risk import calculate_risk_analytics
from strategy import Action, StrategyContext


def data(symbols=("A",), prices=((10, 11, 12, 13, 14),)):
    rows = []
    dates = pd.date_range("2025-01-01", periods=len(prices[0]))
    for symbol, values in zip(symbols, prices):
        rows.extend({"date": date, "symbol": symbol, "open": price, "high": price,
                     "low": price, "close": price, "volume": 100}
                    for date, price in zip(dates, values))
    return pd.DataFrame(rows)


class CapabilityTests(unittest.TestCase):
    def test_buy_and_hold_example_runs(self):
        engine = BacktestEngine(DataFrameFeed(data()), BuyAndHoldStrategy("A", 2), 100)
        engine.run()
        self.assertEqual(len(engine.orders), 1)
        self.assertEqual(engine.portfolio.positions["A"].quantity, 2)

    def test_moving_average_example_produces_signal(self):
        strategy = MovingAverageStrategy("A", 2, 3, 1)
        frame = data()
        context = StrategyContext(frame.date.iloc[-1], 100, 100, {}, {"A": 14})
        signal = strategy.generate_signal(frame, context)
        self.assertEqual((signal.action, signal.quantity), (Action.BUY, 1))

    def test_target_weight_example_runs(self):
        engine = BacktestEngine(DataFrameFeed(data()), TargetWeightStrategy("A", .5), 100)
        engine.run()
        self.assertGreater(engine.portfolio.positions["A"].quantity, 0)

    def test_equal_weight_example_weights(self):
        frame = data(("A", "B"), ((10,), (20,)))
        context = StrategyContext(frame.date.iloc[0], 100, 100, {}, {"A": 10, "B": 20})
        signals = EqualWeightPortfolioStrategy().generate_signal(frame, context)
        self.assertEqual([signal.target_weight for signal in signals], [.5, .5])

    def test_extended_performance_metrics(self):
        curve = pd.DataFrame({"equity": [100, 110, 99, 120]})
        fills = [Fill("A", "BUY", 1, 10, 0, pd.Timestamp("2025-01-01")),
                 Fill("A", "SELL", 1, 12, 0, pd.Timestamp("2025-01-02")),
                 Fill("B", "BUY", 1, 10, 0, pd.Timestamp("2025-01-01")),
                 Fill("B", "SELL", 1, 9, 0, pd.Timestamp("2025-01-02"))]
        metrics = calculate_metrics(curve, 100, fills=fills)
        self.assertNotEqual(metrics["sortino"], 0)
        self.assertNotEqual(metrics["calmar"], 0)
        self.assertEqual(metrics["win_rate"], .5)
        self.assertEqual(metrics["profit_factor"], 2)

    def test_performance_edges_are_finite(self):
        for curve in (pd.DataFrame(), pd.DataFrame({"equity": [100, 100]})):
            metrics = calculate_metrics(curve, 100, fills=[])
            self.assertTrue(all(np.isfinite(value) for value in metrics.values()))

    def test_risk_analytics(self):
        risk = calculate_risk_analytics({"A": 5, "B": -2}, {"A": 10, "B": 10}, 100, 70)
        self.assertEqual(risk["gross_exposure"], .7)
        self.assertEqual(risk["net_exposure"], .3)
        self.assertEqual(risk["position_concentration"], .5)
        self.assertEqual(risk["cash_ratio"], .7)

    def test_default_config_loads(self):
        config = load_config(Path("config/default.yaml"))
        self.assertEqual(config.initial_cash, 100_000)
        self.assertEqual(config.execution_type, "market")
        self.assertTrue(config.benchmark)

    def test_logging_does_not_change_results(self):
        frame = data()
        old_level = logging.getLogger().level
        logging.getLogger().setLevel(logging.ERROR)
        quiet = BacktestEngine(DataFrameFeed(frame), BuyAndHoldStrategy("A"), 100).run()
        logging.getLogger().setLevel(logging.INFO)
        verbose = BacktestEngine(DataFrameFeed(frame), BuyAndHoldStrategy("A"), 100).run()
        logging.getLogger().setLevel(old_level)
        pd.testing.assert_frame_equal(quiet, verbose)

    def test_cli_legacy_and_config_modes(self):
        root = Path(__file__).resolve().parents[1]
        commands = ([sys.executable, "main.py"],
                    [sys.executable, "main.py", "--data", "data/multi_stock_sample.csv"],
                    [sys.executable, "main.py", "--config", "config/default.yaml"])
        for command in commands:
            result = subprocess.run(command, cwd=root, capture_output=True, text=True, timeout=60)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("# Backtest Report", result.stdout)


if __name__ == "__main__":
    unittest.main()
