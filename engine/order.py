from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum

from engine.exceptions import InvalidOrderError


class OrderType(str, Enum):
    MARKET = "MARKET"
    LIMIT = "LIMIT"


class TimeInForce(str, Enum):
    DAY = "DAY"
    GTC = "GTC"
    IOC = "IOC"


@dataclass(frozen=True)
class Order:
    """An instruction to trade, not a record of execution."""

    symbol: str
    direction: str
    quantity: float
    timestamp: datetime
    order_type: OrderType | str = OrderType.MARKET
    price: float | None = None
    time_in_force: TimeInForce | str = TimeInForce.GTC

    def __post_init__(self) -> None:
        direction = self.direction.upper()
        order_type = OrderType(self.order_type.upper() if isinstance(self.order_type, str) else self.order_type)
        time_in_force = TimeInForce(
            self.time_in_force.upper() if isinstance(self.time_in_force, str) else self.time_in_force
        )
        if direction not in {"BUY", "SELL"}:
            raise InvalidOrderError("direction must be BUY or SELL")
        if self.quantity <= 0:
            raise InvalidOrderError("quantity must be positive")
        if self.price is not None and self.price <= 0:
            raise InvalidOrderError("limit price must be positive when supplied")
        object.__setattr__(self, "symbol", str(self.symbol))
        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "quantity", float(self.quantity))
        object.__setattr__(self, "order_type", order_type)
        object.__setattr__(self, "time_in_force", time_in_force)
        if self.price is not None:
            object.__setattr__(self, "price", float(self.price))
