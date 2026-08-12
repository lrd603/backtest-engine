from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from engine.exceptions import InvalidOrderError


@dataclass(frozen=True)
class Fill:
    """The immutable result of an executed order."""

    symbol: str
    direction: str
    quantity: float
    price: float
    commission: float
    timestamp: datetime

    def __post_init__(self) -> None:
        direction = self.direction.upper()
        if direction not in {"BUY", "SELL"}:
            raise InvalidOrderError("fill direction must be BUY or SELL")
        if self.quantity <= 0 or self.price <= 0 or self.commission < 0:
            raise InvalidOrderError("fill quantity and price must be positive; commission cannot be negative")
        object.__setattr__(self, "symbol", str(self.symbol))
        object.__setattr__(self, "direction", direction)
        object.__setattr__(self, "quantity", float(self.quantity))
        object.__setattr__(self, "price", float(self.price))
        object.__setattr__(self, "commission", float(self.commission))
