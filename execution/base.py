from __future__ import annotations

from abc import ABC, abstractmethod

from data.base import MarketEvent
from engine.order import Order
from execution.fill import Fill
from execution.result import ExecutionResult


class ExecutionHandler(ABC):
    @abstractmethod
    def execute_result(self, order: Order, market_event: MarketEvent) -> ExecutionResult:
        """Evaluate one order; result supports zero or many fills."""
        raise NotImplementedError

    def execute(self, order: Order, market_event: MarketEvent) -> Fill | None:
        """Compatibility API returning the first complete fill, or None if pending."""
        result = self.execute_result(order, market_event)
        return result.fills[0] if result.fills else None
