from __future__ import annotations

from dataclasses import dataclass
from collections.abc import Mapping, Sequence

from execution.borrow import BorrowAvailabilityModel, UnlimitedBorrowAvailability
from execution.fill import Fill
from engine.exceptions import InsufficientCashError, InvalidOrderError
from portfolio.position import Position


@dataclass(frozen=True)
class PortfolioSnapshot:
    cash: float
    positions: dict[str, Position]


class Portfolio:
    def __init__(self, cash: float, allow_short: bool = False,
                 max_gross_leverage: float = 1.0, initial_margin_rate: float | None = None,
                 maintenance_margin_rate: float = 0.25,
                 enable_margin_call: bool = False,
                 borrow_availability: BorrowAvailabilityModel | None = None) -> None:
        if cash < 0:
            raise InsufficientCashError("cash cannot be negative")
        if max_gross_leverage <= 0 or (initial_margin_rate is not None and initial_margin_rate < 0) or maintenance_margin_rate < 0:
            raise ValueError("account margin parameters must be non-negative and leverage positive")
        self.initial_cash = float(cash)
        self.cash = float(cash)
        self.allow_short = bool(allow_short)
        self.max_gross_leverage = float(max_gross_leverage)
        self.initial_margin_rate = (1.0 / self.max_gross_leverage
                                    if initial_margin_rate is None else float(initial_margin_rate))
        self.maintenance_margin_rate = float(maintenance_margin_rate)
        self.enable_margin_call = bool(enable_margin_call)
        self.borrow_availability = borrow_availability or UnlimitedBorrowAvailability()
        self.positions: dict[str, Position] = {}
        self.equity_history: list[dict] = []
        self.accrued_borrow_cost = 0.0
        self.borrow_cost_history: list[dict] = []

    @property
    def position_count(self) -> int:
        return sum(abs(p.quantity) > 1e-12 for p in self.positions.values())

    def quantities(self) -> dict[str, float]:
        return {symbol: p.quantity for symbol, p in self.positions.items() if abs(p.quantity) > 1e-12}

    def update_prices(self, prices: Mapping[str, float]) -> None:
        for symbol, price in prices.items():
            if symbol in self.positions and price > 0:
                self.positions[symbol].last_price = float(price)

    def portfolio_value(self, prices: Mapping[str, float] | None = None) -> float:
        if prices:
            self.update_prices(prices)
        return sum(p.market_value for p in self.positions.values())

    def gross_exposure_value(self, prices: Mapping[str, float] | None = None) -> float:
        if prices:
            self.update_prices(prices)
        return sum(abs(p.market_value) for p in self.positions.values())

    def short_exposure_value(self, prices: Mapping[str, float] | None = None) -> float:
        if prices:
            self.update_prices(prices)
        return sum(abs(min(p.market_value, 0.0)) for p in self.positions.values())

    def total_equity(self, prices: Mapping[str, float] | None = None) -> float:
        return self.cash + self.portfolio_value(prices)

    def equity(self, prices: Mapping[str, float] | None = None) -> float:
        return self.total_equity(prices)

    def gross_leverage(self, prices: Mapping[str, float] | None = None) -> float:
        equity = self.total_equity(prices)
        gross = self.gross_exposure_value()
        return gross / equity if equity > 0 else float("inf")

    def margin_ratio(self, prices: Mapping[str, float] | None = None) -> float:
        equity = self.total_equity(prices)
        gross = self.gross_exposure_value()
        return equity / gross if gross > 0 else 0.0

    def maintenance_margin_required(self, prices: Mapping[str, float] | None = None) -> float:
        return self.gross_exposure_value(prices) * self.maintenance_margin_rate

    def is_margin_call(self, prices: Mapping[str, float] | None = None) -> bool:
        if self.gross_exposure_value(prices) <= 0:
            return False
        return self.total_equity() < self.maintenance_margin_required()

    def apply_fill(self, fill: Fill) -> None:
        if not isinstance(fill, Fill):
            raise InvalidOrderError("Portfolio.apply_fill accepts Fill only")
        position = self.positions.get(fill.symbol, Position(fill.symbol))
        old_quantity = position.quantity
        signed_fill = fill.quantity if fill.direction == "BUY" else -fill.quantity
        new_quantity = old_quantity + signed_fill
        value = fill.price * fill.quantity
        self.cash += value - fill.commission if fill.direction == "SELL" else -(value + fill.commission)
        if old_quantity == 0 or old_quantity * signed_fill > 0:
            units = abs(old_quantity) + fill.quantity
            position.average_price = (position.average_price * abs(old_quantity) + fill.price * fill.quantity) / units
        elif abs(signed_fill) > abs(old_quantity):
            position.average_price = fill.price
        position.quantity = new_quantity
        position.last_price = fill.price
        if abs(new_quantity) <= 1e-12:
            self.positions.pop(fill.symbol, None)
        else:
            self.positions[fill.symbol] = position

    def snapshot(self) -> PortfolioSnapshot:
        return PortfolioSnapshot(self.cash, {s: Position(p.symbol, p.quantity, p.average_price, p.last_price)
                                             for s, p in self.positions.items()})

    def restore(self, snapshot: PortfolioSnapshot) -> None:
        self.cash, self.positions = snapshot.cash, snapshot.positions

    def _validate_account(self) -> None:
        if not self.allow_short and any(p.quantity < -1e-12 for p in self.positions.values()):
            raise InvalidOrderError("short selling is disabled")
        for symbol, position in self.positions.items():
            if position.quantity < -self.borrow_availability.available_quantity(symbol) - 1e-12:
                raise InvalidOrderError(f"borrow availability exceeded for {symbol}")
        equity = self.total_equity()
        gross = self.gross_exposure_value()
        if equity <= 0:
            raise InsufficientCashError("account equity must remain positive")
        if gross / equity > self.max_gross_leverage + 1e-12:
            raise InvalidOrderError("maximum gross leverage exceeded")
        if equity + 1e-12 < gross * self.initial_margin_rate:
            raise InvalidOrderError("initial margin requirement not met")

    def apply_fills(self, fills: Sequence[Fill]) -> None:
        snapshot = self.snapshot()
        try:
            for fill in fills:
                self.apply_fill(fill)
            self._validate_account()
        except Exception:
            self.restore(snapshot)
            raise

    def accrue_borrow_cost(self, amount: float, timestamp=None) -> float:
        amount = max(float(amount), 0.0)
        self.cash -= amount
        self.accrued_borrow_cost += amount
        self.borrow_cost_history.append({"date": timestamp, "borrow_cost": amount})
        return amount

    def record(self, timestamp, prices: Mapping[str, float]) -> dict[str, object]:
        row = {"date": timestamp, "equity": self.total_equity(prices), "cash": self.cash}
        self.equity_history.append(row)
        return row
