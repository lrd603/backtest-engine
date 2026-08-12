from __future__ import annotations

import pandas as pd

from data.base import MarketEvent
from engine.order import Order, OrderType
from execution.base import ExecutionHandler
from execution.cost import CommissionModel, TradingCost
from execution.fill import Fill
from execution.result import ExecutionResult, OrderStatus
from execution.liquidity import LiquidityModel
from execution.slippage import FixedSlippage, SlippageModel


class MarketExecution(ExecutionHandler):
    """Deterministic MARKET and bar-based LIMIT execution."""

    def __init__(self, cost_model: CommissionModel | None = None,
                 price_model=None, slippage_model: SlippageModel | None = None) -> None:
        self.cost_model = cost_model or TradingCost()
        self.price_model = price_model
        self.slippage_model = slippage_model or FixedSlippage()
        self.liquidity_model: LiquidityModel | None = None

    def with_liquidity(self, model: LiquidityModel | None) -> "MarketExecution":
        self.liquidity_model = model
        return self

    def execute_result(self, order: Order, market_event: MarketEvent) -> ExecutionResult:
        bars = market_event.bars[market_event.bars["symbol"].astype(str) == order.symbol]
        if bars.empty:
            return ExecutionResult(order, OrderStatus.REJECTED, reason="market price missing")
        bar = bars.iloc[-1]
        if order.order_type == OrderType.MARKET:
            reference = float(bar["close"])
        elif order.order_type == OrderType.LIMIT:
            if order.price is None:
                return ExecutionResult(order, OrderStatus.REJECTED, reason="limit price missing")
            touched = float(bar["low"]) <= order.price if order.direction == "BUY" else float(bar["high"]) >= order.price
            if not touched:
                status = OrderStatus.CANCELLED if order.time_in_force.value == "IOC" else OrderStatus.PENDING
                return ExecutionResult(order, status, reason="limit not reached")
            reference = min(order.price, float(bar["open"])) if order.direction == "BUY" else max(order.price, float(bar["open"]))
        else:
            return ExecutionResult(order, OrderStatus.REJECTED, reason="unsupported order type")

        fill_quantity = order.quantity
        if self.liquidity_model is not None:
            if "volume" not in bar.index or pd.isna(bar["volume"]):
                return ExecutionResult(order, OrderStatus.REJECTED, reason="bar volume missing")
            fill_quantity = min(order.quantity, self.liquidity_model.max_fill_quantity(float(bar["volume"])))
            if fill_quantity <= 0:
                status = OrderStatus.CANCELLED if order.time_in_force.value == "IOC" else OrderStatus.PENDING
                return ExecutionResult(order, status, reason="no available liquidity")

        price = self.price_model(order, reference) if self.price_model else self.slippage_model.apply(order.direction, reference)
        if price <= 0:
            return ExecutionResult(order, OrderStatus.REJECTED, reason="invalid execution price")
        fill = Fill(order.symbol, order.direction, fill_quantity, price,
                    self.cost_model.commission(price, fill_quantity), market_event.timestamp)
        if fill_quantity >= order.quantity - 1e-12:
            status = OrderStatus.FILLED
        elif order.time_in_force.value == "IOC":
            status = OrderStatus.CANCELLED
        else:
            status = OrderStatus.PENDING
        return ExecutionResult(order, status, [fill],
                               None if status == OrderStatus.FILLED else "remaining quantity")
