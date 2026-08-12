from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

from engine.order import Order
from execution.fill import Fill


class OrderStatus(str, Enum):
    CREATED = "CREATED"
    FILLED = "FILLED"
    REJECTED = "REJECTED"
    CANCELLED = "CANCELLED"
    PENDING = "PENDING"


@dataclass(frozen=True)
class ExecutionResult:
    """One order lifecycle result; fills is a list for future partial fills."""

    order: Order
    status: OrderStatus
    fills: list[Fill] = field(default_factory=list)
    reason: str | None = None


@dataclass
class PendingOrderState:
    original_order: Order
    remaining_quantity: float
    accumulated_fills: list[Fill] = field(default_factory=list)

    @property
    def current_order(self) -> Order:
        from dataclasses import replace
        return replace(self.original_order, quantity=self.remaining_quantity)
