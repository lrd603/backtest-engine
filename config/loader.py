from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import yaml


@dataclass(frozen=True)
class FrameworkConfig:
    initial_cash: float = 100_000.0
    commission_rate: float = 0.0003
    slippage: float = 0.0
    benchmark: bool = True
    execution_type: str = "market"
    liquidity_enabled: bool = False
    max_participation_rate: float = 0.1
    allow_short: bool = False
    max_gross_leverage: float = 1.0
    initial_margin_rate: float = 1.0
    maintenance_margin_rate: float = 0.25
    enable_margin_call: bool = False
    borrow_enabled: bool = False
    annual_borrow_rate: float = 0.0


def load_config(path: str | Path | None = None) -> FrameworkConfig:
    if path is None:
        return FrameworkConfig()
    values = yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}
    execution = values.get("execution", {})
    portfolio = values.get("portfolio", {})
    borrow = values.get("borrow", {})
    config = FrameworkConfig(
        initial_cash=float(values.get("initial_cash", 100_000.0)),
        commission_rate=float(values.get("commission_rate", 0.0003)),
        slippage=float(values.get("slippage", 0.0)),
        benchmark=bool(values.get("benchmark", True)),
        execution_type=str(execution.get("type", "market")).lower(),
        liquidity_enabled=bool(execution.get("liquidity", {}).get("enabled", False)),
        max_participation_rate=float(
            execution.get("liquidity", {}).get("max_participation_rate", 0.1)
        ),
        allow_short=bool(portfolio.get("allow_short", False)),
        max_gross_leverage=float(portfolio.get("max_gross_leverage", 1.0)),
        initial_margin_rate=float(portfolio.get("initial_margin_rate", 1.0)),
        maintenance_margin_rate=float(portfolio.get("maintenance_margin_rate", 0.25)),
        enable_margin_call=bool(portfolio.get("enable_margin_call", False)),
        borrow_enabled=bool(borrow.get("enabled", False)),
        annual_borrow_rate=float(borrow.get("annual_rate", 0.0)),
    )
    if config.initial_cash <= 0 or config.commission_rate < 0 or config.slippage < 0:
        raise ValueError("initial_cash must be positive; costs cannot be negative")
    if config.execution_type != "market":
        raise ValueError("only market execution is currently supported")
    if not 0 < config.max_participation_rate <= 1:
        raise ValueError("max_participation_rate must be in (0, 1]")
    if config.max_gross_leverage <= 0:
        raise ValueError("max_gross_leverage must be positive")
    if min(config.initial_margin_rate, config.maintenance_margin_rate,
           config.annual_borrow_rate) < 0:
        raise ValueError("margin and borrow rates cannot be negative")
    return config
