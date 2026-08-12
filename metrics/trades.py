from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from collections.abc import Sequence

from execution.fill import Fill


@dataclass(frozen=True)
class RoundTrip:
    symbol: str
    entry_time: datetime
    exit_time: datetime
    entry_price: float
    exit_price: float
    quantity: float
    gross_pnl: float
    commission: float
    net_pnl: float
    return_pct: float
    side: str = "LONG"


def reconstruct_round_trips(fills: Sequence[Fill]) -> list[RoundTrip]:
    """Reconstruct long/short trips and split fills that cross through zero."""
    states: dict[str, dict] = {}
    trips: list[RoundTrip] = []
    for fill in fills:
        remaining = fill.quantity
        fill_commission_per_unit = fill.commission / fill.quantity
        direction_sign = 1 if fill.direction == "BUY" else -1
        while remaining > 1e-12:
            state = states.get(fill.symbol)
            if state is None:
                states[fill.symbol] = {
                    "side": "LONG" if direction_sign > 0 else "SHORT",
                    "quantity": remaining, "entry_value": fill.price * remaining,
                    "entry_commission": fill_commission_per_unit * remaining,
                    "entry_time": fill.timestamp, "exit_value": 0.0,
                    "exit_commission": 0.0, "closed_entry_commission": 0.0,
                    "closed_quantity": 0.0,
                }
                remaining = 0.0
                continue
            state_sign = 1 if state["side"] == "LONG" else -1
            if direction_sign == state_sign:
                state["entry_value"] += fill.price * remaining
                state["entry_commission"] += fill_commission_per_unit * remaining
                state["quantity"] += remaining
                remaining = 0.0
                continue

            close_quantity = min(remaining, state["quantity"])
            average_entry = state["entry_value"] / state["quantity"]
            allocated_entry_commission = state["entry_commission"] * close_quantity / state["quantity"]
            state["entry_value"] -= average_entry * close_quantity
            state["entry_commission"] -= allocated_entry_commission
            state["quantity"] -= close_quantity
            state["exit_value"] += fill.price * close_quantity
            state["exit_commission"] += fill_commission_per_unit * close_quantity
            state["closed_entry_commission"] += allocated_entry_commission
            state["closed_quantity"] += close_quantity
            remaining -= close_quantity
            if state["quantity"] <= 1e-12:
                quantity = state["closed_quantity"]
                entry_value = average_entry * quantity
                exit_value = state["exit_value"]
                gross = exit_value - entry_value if state["side"] == "LONG" else entry_value - exit_value
                commission = state["closed_entry_commission"] + state["exit_commission"]
                net = gross - commission
                trips.append(RoundTrip(
                    fill.symbol, state["entry_time"], fill.timestamp,
                    average_entry, exit_value / quantity, quantity, gross,
                    commission, net, net / entry_value if entry_value else 0.0,
                    state["side"],
                ))
                states.pop(fill.symbol, None)
    return trips
