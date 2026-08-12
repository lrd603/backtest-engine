from __future__ import annotations

from abc import ABC, abstractmethod


class CommissionModel(ABC):
    @abstractmethod
    def commission(self, price: float, quantity: float) -> float:
        raise NotImplementedError


class PercentageCommission(CommissionModel):
    def __init__(self, rate: float = 0.0) -> None:
        if rate < 0:
            raise ValueError("commission rate cannot be negative")
        self.rate = float(rate)

    def commission(self, price: float, quantity: float) -> float:
        return abs(float(price) * float(quantity)) * self.rate


class MinimumCommission(PercentageCommission):
    def __init__(self, rate: float = 0.0, minimum_fee: float = 0.0) -> None:
        super().__init__(rate)
        if minimum_fee < 0:
            raise ValueError("minimum fee cannot be negative")
        self.minimum_fee = float(minimum_fee)

    def commission(self, price: float, quantity: float) -> float:
        return max(super().commission(price, quantity), self.minimum_fee)


class TradingCost(PercentageCommission):
    """Backward-compatible name for PercentageCommission."""

    def __init__(self, commission_rate: float = 0.0) -> None:
        super().__init__(commission_rate)

    @property
    def commission_rate(self) -> float:
        return self.rate
