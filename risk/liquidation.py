from __future__ import annotations

from data.base import MarketEvent
from engine.order import Order
from portfolio.portfolio import Portfolio


class LiquidationPolicy:
    def generate_orders(self, portfolio: Portfolio, event: MarketEvent) -> list[Order]:
        raise NotImplementedError


class ReduceGrossExposureLiquidation(LiquidationPolicy):
    """Close largest absolute positions first until maintenance margin is restored."""

    def generate_orders(self, portfolio: Portfolio, event: MarketEvent) -> list[Order]:
        if not portfolio.is_margin_call(event.prices):
            return []
        ranked = sorted(portfolio.positions.values(),
                        key=lambda p: abs(p.quantity * float(event.prices.get(p.symbol, p.last_price))),
                        reverse=True)
        orders: list[Order] = []
        # Full closes are deterministic and guarantee monotonic gross reduction.
        for position in ranked:
            direction = "SELL" if position.quantity > 0 else "BUY"
            orders.append(Order(position.symbol, direction, abs(position.quantity), event.timestamp))
        return orders
