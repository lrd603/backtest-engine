from __future__ import annotations

from collections.abc import Mapping


def calculate_risk_analytics(positions: Mapping[str, float], prices: Mapping[str, float],
                             equity: float, cash: float,
                             max_gross_leverage: float = 1.0,
                             maintenance_margin_rate: float = 0.25,
                             borrow_cost: float = 0.0) -> dict[str, float]:
    values = [float(quantity) * float(prices.get(symbol, 0.0))
              for symbol, quantity in positions.items()]
    keys = ("long_exposure", "short_exposure", "gross_exposure", "net_exposure",
            "position_concentration", "cash_ratio", "margin_ratio",
            "maintenance_margin_required", "borrow_cost", "leverage_headroom")
    if equity <= 0:
        return {key: 0.0 for key in keys}
    long_value = sum(max(value, 0.0) for value in values)
    short_value = sum(abs(min(value, 0.0)) for value in values)
    gross_value = long_value + short_value
    gross_leverage = gross_value / equity
    return {
        "long_exposure": long_value / equity,
        "short_exposure": short_value / equity,
        "gross_exposure": (long_value + short_value) / equity,
        "net_exposure": (long_value - short_value) / equity,
        "position_concentration": max((abs(value) / equity for value in values), default=0.0),
        "cash_ratio": cash / equity,
        "margin_ratio": equity / gross_value if gross_value > 0 else 0.0,
        "maintenance_margin_required": gross_value * maintenance_margin_rate,
        "borrow_cost": float(borrow_cost),
        "leverage_headroom": max(max_gross_leverage - gross_leverage, 0.0),
    }
