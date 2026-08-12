from __future__ import annotations

from abc import ABC, abstractmethod


class SlippageModel(ABC):
    @abstractmethod
    def apply(self, direction: str, price: float) -> float:
        raise NotImplementedError


class FixedSlippage(SlippageModel):
    def __init__(self, amount: float = 0.0) -> None:
        if amount < 0:
            raise ValueError("slippage cannot be negative")
        self.amount = float(amount)

    def apply(self, direction: str, price: float) -> float:
        return price + self.amount if direction.upper() == "BUY" else price - self.amount


class PercentageSlippage(SlippageModel):
    def __init__(self, rate: float = 0.0) -> None:
        if rate < 0:
            raise ValueError("slippage cannot be negative")
        self.rate = float(rate)

    def apply(self, direction: str, price: float) -> float:
        multiplier = 1.0 + self.rate if direction.upper() == "BUY" else 1.0 - self.rate
        return price * multiplier
