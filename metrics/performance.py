from __future__ import annotations

from collections.abc import Sequence

import numpy as np
import pandas as pd

from execution.fill import Fill
from metrics.trades import RoundTrip, reconstruct_round_trips


METRIC_KEYS = (
    "return", "annual_return", "volatility", "sharpe", "drawdown", "turnover",
    "sortino", "calmar", "win_rate", "profit_factor", "long_trade_count", "short_trade_count",
)


def _finite(value: float) -> float:
    return float(value) if np.isfinite(value) else 0.0


def _trade_outcomes(fills: Sequence[Fill]) -> list[float]:
    """Return realised P&L per sell fill using average-cost matching."""
    quantities: dict[str, float] = {}
    average_costs: dict[str, float] = {}
    outcomes: list[float] = []
    for fill in fills:
        quantity = quantities.get(fill.symbol, 0.0)
        average = average_costs.get(fill.symbol, 0.0)
        if fill.direction == "BUY":
            new_quantity = quantity + fill.quantity
            average_costs[fill.symbol] = (
                (average * quantity + fill.price * fill.quantity + fill.commission) / new_quantity
            )
            quantities[fill.symbol] = new_quantity
        elif quantity > 0:
            matched = min(quantity, fill.quantity)
            outcomes.append((fill.price - average) * matched - fill.commission)
            quantities[fill.symbol] = quantity - matched
            if quantities[fill.symbol] <= 1e-12:
                average_costs.pop(fill.symbol, None)
    return outcomes


def calculate_metrics(equity_curve: pd.DataFrame, initial_cash: float,
                      turnover_records: Sequence[dict[str, float]] | None = None,
                      periods_per_year: int = 252,
                      fills: Sequence[Fill] | None = None,
                      round_trips: Sequence[RoundTrip] | None = None) -> dict[str, float]:
    if equity_curve is None or equity_curve.empty or "equity" not in equity_curve:
        return {key: 0.0 for key in METRIC_KEYS}
    equity = equity_curve["equity"].astype(float).replace([np.inf, -np.inf], np.nan).dropna()
    if equity.empty or initial_cash <= 0:
        return {key: 0.0 for key in METRIC_KEYS}

    returns = equity.pct_change().replace([np.inf, -np.inf], np.nan).dropna()
    total_return = equity.iloc[-1] / initial_cash - 1.0
    periods = max(len(equity) - 1, 1)
    annual_return = (equity.iloc[-1] / initial_cash) ** (periods_per_year / periods) - 1.0
    standard_deviation = returns.std(ddof=1) if len(returns) > 1 else 0.0
    volatility = standard_deviation * np.sqrt(periods_per_year) if standard_deviation > 0 else 0.0
    sharpe = returns.mean() / standard_deviation * np.sqrt(periods_per_year) if standard_deviation > 0 else 0.0
    downside = returns[returns < 0]
    downside_deviation = np.sqrt((downside ** 2).mean()) if not downside.empty else 0.0
    sortino = returns.mean() / downside_deviation * np.sqrt(periods_per_year) if downside_deviation > 0 else 0.0
    drawdown = (equity / equity.cummax() - 1.0).min()
    calmar = annual_return / abs(drawdown) if drawdown < 0 else 0.0
    turnover = sum(float(row.get("turnover", 0.0)) for row in (turnover_records or []))

    trips = list(round_trips) if round_trips is not None else reconstruct_round_trips(fills or [])
    outcomes = [trip.net_pnl for trip in trips]
    wins = [value for value in outcomes if value > 0]
    losses = [value for value in outcomes if value < 0]
    win_rate = len(wins) / len(outcomes) if outcomes else 0.0
    gross_profit = sum(wins)
    gross_loss = abs(sum(losses))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else 0.0

    long_count = sum(trip.side == "LONG" for trip in trips)
    short_count = sum(trip.side == "SHORT" for trip in trips)
    values = (total_return, annual_return, volatility, sharpe, drawdown, turnover,
              sortino, calmar, win_rate, profit_factor, long_count, short_count)
    return {key: _finite(value) for key, value in zip(METRIC_KEYS, values)}
