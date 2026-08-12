from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum
from typing import Mapping, Sequence

import pandas as pd

from engine.exceptions import InvalidSignalError


class Action(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"
    TARGET = "TARGET"


@dataclass(frozen=True)
class Signal:
    """A strategy's market-independent trading intent."""

    symbol: str
    action: Action | str
    quantity: float | None = None
    target_weight: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "symbol", str(self.symbol))
        object.__setattr__(self, "action", Action(self.action.upper() if isinstance(self.action, str) else self.action))
        if self.quantity is not None and self.target_weight is not None:
            raise InvalidSignalError("Signal can specify quantity or target_weight, not both")
        if self.action in {Action.BUY, Action.SELL}:
            if self.quantity is None or self.quantity <= 0 or self.target_weight is not None:
                raise InvalidSignalError("BUY and SELL require a positive quantity and forbid target_weight")
        elif self.action == Action.TARGET:
            if self.target_weight is None or self.quantity is not None:
                raise InvalidSignalError("TARGET requires target_weight and forbids quantity")
        elif self.quantity is not None or self.target_weight is not None:
            raise InvalidSignalError("HOLD forbids quantity and target_weight")
        if self.target_weight is not None and not -1 <= self.target_weight <= 1:
            raise InvalidSignalError("target_weight must be between -1 and 1")


@dataclass(frozen=True)
class StrategyContext:
    timestamp: pd.Timestamp
    cash: float
    equity: float
    positions: Mapping[str, float]
    prices: Mapping[str, float]


class BaseStrategy(ABC):
    @property
    def name(self) -> str:
        return self.__class__.__name__

    @abstractmethod
    def generate_signal(
        self, data: pd.DataFrame, context: StrategyContext
    ) -> Signal | Sequence[Signal] | None:
        """Return trading intent(s); never mutate portfolio or create orders."""
        raise NotImplementedError


SignalOutput = Signal | Sequence[Signal] | None


def normalize_signals(value: SignalOutput) -> list[Signal]:
    if value is None:
        return []
    if isinstance(value, Signal):
        return [value]
    if isinstance(value, Sequence) and not isinstance(value, (str, bytes)):
        signals = list(value)
        if not all(isinstance(item, Signal) for item in signals):
            raise InvalidSignalError("generate_signal must return Signal objects")
        return signals
    raise InvalidSignalError("generate_signal must return Signal, a sequence of Signal, or None")
