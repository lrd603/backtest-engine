from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

from benchmark import BuyAndHoldBenchmark
from config import load_config
from data.loader import load_market_data
from engine import BacktestEngine
from execution import (MarketExecution, PercentageSlippage, TradingCost,
                       VolumeParticipationModel, PercentageBorrowCost,
                       ZeroBorrowCost)
from metrics import calculate_metrics
from report import generate_markdown_report, save_drawdown_curve_plot, save_equity_curve_plot
from risk import calculate_risk_analytics
from strategy import Action, BaseStrategy, Signal, StrategyContext


class ExampleTrendStrategy(BaseStrategy):
    """CLI demonstration only; it is not part of the framework package."""

    def __init__(self, lookback: int = 5):
        self.lookback = lookback

    def generate_signal(self, data: pd.DataFrame, context: StrategyContext):
        signals = []
        for symbol in sorted(context.prices):
            closes = data[data["symbol"] == symbol]["close"].astype(float)
            if len(closes) <= self.lookback:
                signals.append(Signal(symbol, Action.HOLD))
            elif closes.iloc[-1] > closes.iloc[-self.lookback - 1]:
                signals.append(Signal(symbol, Action.TARGET, target_weight=0.95 / len(context.prices)))
            else:
                signals.append(Signal(symbol, Action.TARGET, target_weight=0.0))
        return signals


def parse_args():
    parser = argparse.ArgumentParser(description="General backtesting framework example")
    parser.add_argument("--data", default="data/sample_data.csv", help="standard OHLCV CSV path")
    parser.add_argument("--config", default=None, help="framework YAML configuration path")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    logger = logging.getLogger(__name__)
    root = Path(__file__).resolve().parent
    path = Path(args.data)
    data = load_market_data(path if path.is_absolute() else root / path)
    logger.info("Data loaded: %d rows", len(data))
    config_path = Path(args.config) if args.config else None
    if config_path is not None and not config_path.is_absolute():
        config_path = root / config_path
    config = load_config(config_path)
    initial_cash = config.initial_cash
    execution = MarketExecution(
        TradingCost(config.commission_rate),
        slippage_model=PercentageSlippage(config.slippage),
    )
    if config.liquidity_enabled:
        execution.with_liquidity(VolumeParticipationModel(config.max_participation_rate))
    strategy = ExampleTrendStrategy()
    engine = BacktestEngine(
        data, strategy, initial_cash, execution=execution,
        allow_short=config.allow_short,
        max_gross_leverage=config.max_gross_leverage,
        initial_margin_rate=config.initial_margin_rate,
        maintenance_margin_rate=config.maintenance_margin_rate,
        enable_margin_call=config.enable_margin_call,
        borrow_cost_model=(PercentageBorrowCost(config.annual_borrow_rate)
                           if config.borrow_enabled else ZeroBorrowCost()),
    )
    equity_curve = engine.run()
    metrics = calculate_metrics(equity_curve, initial_cash, engine.turnover_records, fills=engine.fills)

    benchmark_curve = BuyAndHoldBenchmark(data, initial_cash).run() if config.benchmark else None
    report_dir = root / "report"
    save_equity_curve_plot(equity_curve, benchmark_curve, report_dir / "equity_curve.png")
    save_drawdown_curve_plot(equity_curve, report_dir / "drawdown_curve.png")
    final_prices = dict(engine.data_feed.data.groupby("symbol")["close"].last()) if hasattr(engine.data_feed, "data") else {}
    risk_metrics = calculate_risk_analytics(
        engine.portfolio.quantities(), final_prices,
        engine.portfolio.total_equity(final_prices), engine.portfolio.cash,
    )
    risk_metrics.update({
        "margin_ratio": engine.portfolio.margin_ratio(final_prices),
        "maintenance_margin_required": engine.portfolio.maintenance_margin_required(final_prices),
        "borrow_cost": engine.portfolio.accrued_borrow_cost,
        "gross_leverage": engine.portfolio.gross_leverage(final_prices),
        "leverage_headroom": max(config.max_gross_leverage - engine.portfolio.gross_leverage(final_prices), 0.0),
        "margin_calls": float(engine.margin_calls),
        "forced_liquidations": float(len(engine.liquidation_orders)),
    })
    report = generate_markdown_report(
        metrics, strategy.name, equity_curve["date"].iloc[0],
        equity_curve["date"].iloc[-1], engine.trade_count, risk_metrics,
    )
    (report_dir / "backtest_report.md").write_text(report, encoding="utf-8")
    logger.info("Report generated")
    print(report)
    print(f"Final equity: {equity_curve['equity'].iloc[-1]:.2f}")
    if benchmark_curve is not None:
        print(f"Benchmark equity: {benchmark_curve['equity'].iloc[-1]:.2f}")
    print(f"Report: {report_dir / 'backtest_report.md'}")


if __name__ == "__main__":
    main()
