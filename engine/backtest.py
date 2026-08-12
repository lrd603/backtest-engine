from __future__ import annotations

import pandas as pd
import logging
from datetime import datetime

from data.base import DataFeed
from data.frame_feed import DataFrameFeed
from engine.order_generator import OrderGenerator
from execution.base import ExecutionHandler
from execution.market import MarketExecution
from execution.result import ExecutionResult, OrderStatus, PendingOrderState
from engine.order import TimeInForce
from execution.borrow import BorrowCostModel, ZeroBorrowCost
from execution.borrow import BorrowAvailabilityModel
from risk.liquidation import LiquidationPolicy, ReduceGrossExposureLiquidation
from engine.exceptions import InsufficientCashError, InvalidOrderError
from portfolio.portfolio import Portfolio
from strategy.base import BaseStrategy, StrategyContext, normalize_signals


class BacktestEngine:
    """Coordinates DataFeed → Strategy → Order → Execution → Portfolio."""

    def __init__(self, data: DataFeed | pd.DataFrame, strategy: BaseStrategy,
                 initial_cash: float, execution: ExecutionHandler | None = None,
                 order_generator: OrderGenerator | None = None,
                 allow_short: bool = False, max_gross_leverage: float = 1.0,
                 initial_margin_rate: float = 1.0,
                 maintenance_margin_rate: float = 0.25,
                 enable_margin_call: bool = False,
                 borrow_cost_model: BorrowCostModel | None = None,
                 borrow_availability: BorrowAvailabilityModel | None = None,
                 liquidation_policy: LiquidationPolicy | None = None) -> None:
        # DataFrame acceptance is retained for API compatibility; run() only consumes DataFeed.
        self.data_feed = data if isinstance(data, DataFeed) else DataFrameFeed(data)
        self.strategy = strategy
        self.initial_cash = float(initial_cash)
        self.execution = execution or MarketExecution()
        self.order_generator = order_generator or OrderGenerator()
        self.allow_short = allow_short
        self.max_gross_leverage = max_gross_leverage
        self.initial_margin_rate = initial_margin_rate
        self.maintenance_margin_rate = maintenance_margin_rate
        self.enable_margin_call = enable_margin_call
        self.borrow_cost_model = borrow_cost_model or ZeroBorrowCost()
        self.borrow_availability = borrow_availability
        self.liquidation_policy = liquidation_policy or ReduceGrossExposureLiquidation()
        self.portfolio = self._new_portfolio()
        self.orders = []
        self.fills = []
        self.trades = self.fills
        self.turnover_records = []
        self.pending_orders = []
        self.rejected_orders = []
        self.execution_results = []
        self.cancelled_orders = []
        self.liquidation_orders = []
        self.liquidation_fills = []
        self.margin_calls = 0

    def _new_portfolio(self) -> Portfolio:
        return Portfolio(
            self.initial_cash, self.allow_short, self.max_gross_leverage,
            self.initial_margin_rate, self.maintenance_margin_rate,
            self.enable_margin_call, self.borrow_availability,
        )

    @property
    def trade_count(self) -> int:
        return len(self.fills)

    def run(self) -> pd.DataFrame:
        logger = logging.getLogger(__name__)
        logger.info("Backtest started")
        self.portfolio = self._new_portfolio()
        self.orders = []
        self.fills = []
        self.trades = self.fills
        self.turnover_records = []
        self.pending_orders = []
        self.rejected_orders = []
        self.execution_results = []
        self.cancelled_orders = []
        self.liquidation_orders = []
        self.liquidation_fills = []
        self.margin_calls = 0
        previous_timestamp = None
        events_processed = 0
        for event in self.data_feed:
            events_processed += 1
            days = max((event.timestamp - previous_timestamp).total_seconds() / 86400.0, 0.0) if previous_timestamp is not None else 0.0
            previous_timestamp = event.timestamp
            short_value = self.portfolio.short_exposure_value(event.prices)
            borrow_cost = self.borrow_cost_model.cost(short_value, days)
            self.portfolio.accrue_borrow_cost(borrow_cost, event.timestamp)

            if self.portfolio.is_margin_call(event.prices):
                self.margin_calls += 1
                if not self.enable_margin_call:
                    logger.warning("Maintenance margin violation; automatic liquidation disabled")
                else:
                    liquidation_orders = self.liquidation_policy.generate_orders(self.portfolio, event)
                    for liquidation_order in liquidation_orders:
                        result = self.execution.execute_result(liquidation_order, event)
                        if result.fills:
                            self.portfolio.apply_fills(result.fills)
                            self.liquidation_orders.append(liquidation_order)
                            self.liquidation_fills.extend(result.fills)
                            self.execution_results.append(result)
                        if not self.portfolio.is_margin_call(event.prices):
                            break
            event_day = event.timestamp.date()
            expired_day = [state for state in self.pending_orders
                           if state.original_order.time_in_force == TimeInForce.DAY
                           and state.original_order.timestamp.date() != event_day]
            for state in expired_day:
                self.pending_orders.remove(state)
                self.cancelled_orders.append(state.original_order)
                self.execution_results.append(
                    ExecutionResult(state.original_order, OrderStatus.CANCELLED,
                                    list(state.accumulated_fills), "DAY expired")
                )
            # Timing convention: the current close is visible to the strategy and is also
            # the default market execution price. This deliberately preserves prior behaviour.
            equity_before = self.portfolio.total_equity(dict(event.prices))
            context = StrategyContext(
                timestamp=event.timestamp, cash=self.portfolio.cash, equity=equity_before,
                positions=self.portfolio.quantities(), prices=dict(event.prices),
            )
            signals = normalize_signals(self.strategy.generate_signal(event.history, context))
            requested = self.order_generator.generate(
                signals, self.portfolio, event.prices, event.timestamp
            )
            active_states = [*self.pending_orders]
            active_states.extend(PendingOrderState(order, order.quantity) for order in requested)
            self.pending_orders = []
            accepted_fills = []
            for state in active_states:
                order = state.current_order
                result = self.execution.execute_result(order, event)
                if result.status == OrderStatus.REJECTED:
                    self.rejected_orders.append(state.original_order)
                    self.execution_results.append(result)
                    continue
                if result.fills:
                    snapshot = self.portfolio.snapshot()
                    try:
                        self.portfolio.apply_fills(result.fills)
                    except (InsufficientCashError, InvalidOrderError) as exc:
                        self.portfolio.restore(snapshot)
                        rejected = ExecutionResult(order, OrderStatus.REJECTED, reason=str(exc))
                        self.rejected_orders.append(state.original_order)
                        self.execution_results.append(rejected)
                        continue
                    accepted_fills.extend(result.fills)
                    state.accumulated_fills.extend(result.fills)
                    state.remaining_quantity -= sum(fill.quantity for fill in result.fills)

                completed = state.remaining_quantity <= 1e-12
                if completed:
                    final = ExecutionResult(state.original_order, OrderStatus.FILLED,
                                            list(state.accumulated_fills))
                    self.execution_results.append(final)
                    continue
                if result.status == OrderStatus.CANCELLED or order.time_in_force == TimeInForce.IOC:
                    self.cancelled_orders.append(state.original_order)
                    self.execution_results.append(
                        ExecutionResult(state.original_order, OrderStatus.CANCELLED,
                                        list(state.accumulated_fills), result.reason)
                    )
                    continue
                self.pending_orders.append(state)
                self.execution_results.append(result)

            self.orders.extend(requested)
            self.fills.extend(accepted_fills)
            traded_value = sum(fill.price * fill.quantity for fill in accepted_fills)
            self.turnover_records.append({
                "date": event.timestamp, "trade_value": traded_value,
                "turnover": traded_value / equity_before if equity_before > 0 else 0.0,
            })
            self.portfolio.record(event.timestamp, dict(event.prices))
            if self.portfolio.gross_leverage(event.prices) > self.max_gross_leverage + 1e-12:
                logger.warning("Gross leverage exceeds configured maximum after market move")
        day_states = [state for state in self.pending_orders
                      if state.original_order.time_in_force == TimeInForce.DAY]
        for state in day_states:
            self.pending_orders.remove(state)
            self.cancelled_orders.append(state.original_order)
            self.execution_results.append(
                ExecutionResult(state.original_order, OrderStatus.CANCELLED,
                                list(state.accumulated_fills), "DAY expired")
            )
        logger.info("Market events processed: %d", events_processed)
        logger.info("Orders generated: %d", len(self.orders))
        logger.info("Fills executed: %d", len(self.fills))
        logger.info("Backtest completed")
        return pd.DataFrame(self.portfolio.equity_history)

    def cancel_order(self, order) -> bool:
        """Cancel one pending order without introducing an order manager."""
        state = next((item for item in self.pending_orders
                      if item is order or item.original_order == order), None)
        if state is None:
            return False
        self.pending_orders.remove(state)
        self.cancelled_orders.append(state.original_order)
        self.execution_results.append(
            ExecutionResult(state.original_order, OrderStatus.CANCELLED,
                            list(state.accumulated_fills), "cancelled by caller")
        )
        return True
