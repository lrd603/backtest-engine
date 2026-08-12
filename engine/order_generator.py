from __future__ import annotations

from collections.abc import Mapping, Sequence
from datetime import datetime

from engine.order import Order
from engine.exceptions import InvalidOrderError
from portfolio.portfolio import Portfolio
from strategy.base import Action, Signal


class OrderGenerator:
    """Converts validated intent into orders without executing them."""

    def __init__(self, allow_leverage: bool = False) -> None:
        self.allow_leverage = allow_leverage

    def generate(self, signals: Sequence[Signal], portfolio: Portfolio,
                 prices: Mapping[str, float], timestamp: datetime) -> list[Order]:
        target_signals = [signal for signal in signals if signal.action == Action.TARGET]
        if not portfolio.allow_short and any(signal.target_weight < 0 for signal in target_signals):
            raise InvalidOrderError("negative target weight requires short selling")
        gross_target_weight = sum(abs(signal.target_weight) for signal in target_signals)
        leverage_limit = float("inf") if self.allow_leverage else portfolio.max_gross_leverage
        if gross_target_weight > leverage_limit + 1e-12:
            raise InvalidOrderError("target gross leverage exceeds account limit")

        equity = portfolio.total_equity(prices)
        orders: list[Order] = []
        for signal in signals:
            if signal.action == Action.HOLD:
                continue
            price = float(prices.get(signal.symbol, 0))
            if price <= 0:
                raise InvalidOrderError(f"missing positive price for {signal.symbol}")

            if signal.action in {Action.BUY, Action.SELL}:
                direction = signal.action.value
                quantity = signal.quantity
            else:
                current = portfolio.positions.get(signal.symbol)
                current_quantity = current.quantity if current else 0.0
                target_quantity = equity * signal.target_weight / price
                difference = target_quantity - current_quantity
                if abs(difference) <= 1e-12:
                    continue
                direction = "BUY" if difference > 0 else "SELL"
                quantity = abs(difference)
            orders.append(Order(signal.symbol, direction, quantity, timestamp))

        # Realise sales first so a target rebalance can fund subsequent purchases.
        return sorted(orders, key=lambda order: order.direction != "SELL")
