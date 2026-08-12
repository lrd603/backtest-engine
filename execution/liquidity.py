from __future__ import annotations

from abc import ABC, abstractmethod


class LiquidityModel(ABC):
    @abstractmethod
    def max_fill_quantity(self, bar_volume: float) -> float:
        raise NotImplementedError


class VolumeParticipationModel(LiquidityModel):
    def __init__(self, max_participation_rate: float) -> None:
        if not 0 < max_participation_rate <= 1:
            raise ValueError("max_participation_rate must be in (0, 1]")
        self.max_participation_rate = float(max_participation_rate)

    def max_fill_quantity(self, bar_volume: float) -> float:
        if bar_volume < 0:
            raise ValueError("bar volume cannot be negative")
        return float(bar_volume) * self.max_participation_rate
