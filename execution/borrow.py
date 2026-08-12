from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Mapping


class BorrowCostModel(ABC):
    @abstractmethod
    def cost(self, short_market_value: float, days: float = 1.0) -> float:
        raise NotImplementedError


class ZeroBorrowCost(BorrowCostModel):
    def cost(self, short_market_value: float, days: float = 1.0) -> float:
        return 0.0


class PercentageBorrowCost(BorrowCostModel):
    def __init__(self, annual_rate: float) -> None:
        if annual_rate < 0:
            raise ValueError("annual borrow rate cannot be negative")
        self.annual_rate = float(annual_rate)

    def cost(self, short_market_value: float, days: float = 1.0) -> float:
        return abs(float(short_market_value)) * self.annual_rate * max(float(days), 0.0) / 365.0


class BorrowAvailabilityModel(ABC):
    @abstractmethod
    def available_quantity(self, symbol: str) -> float:
        raise NotImplementedError


class UnlimitedBorrowAvailability(BorrowAvailabilityModel):
    def available_quantity(self, symbol: str) -> float:
        return float("inf")


class StaticBorrowAvailability(BorrowAvailabilityModel):
    def __init__(self, availability: Mapping[str, float]) -> None:
        self.availability = {str(symbol): max(float(quantity), 0.0)
                             for symbol, quantity in availability.items()}

    def available_quantity(self, symbol: str) -> float:
        return self.availability.get(str(symbol), 0.0)
