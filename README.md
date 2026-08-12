# General Backtesting Framework

A small, asset-neutral backtesting framework. It separates market data delivery,
strategy intent, order creation, execution, accounting, performance, and reporting.
It contains no built-in stock selection, factor, machine-learning, or vendor logic.

## Architecture

```text
CSV → DataLoader → DataFrameFeed → MarketEvent
                                  ↓
Strategy → Signal → OrderGenerator → Order → Execution → ExecutionResult
                                                        ↓
                                                       Fill → Portfolio
                                                               ↓
                                                   Performance → Report
```

## Core workflow

For each `MarketEvent`, `BacktestEngine`:

1. passes `event.history` and a read-only `StrategyContext` to the strategy;
2. validates the returned `Signal` objects;
3. converts signals into `Order` objects with `OrderGenerator`;
4. sends orders and the market event to `ExecutionHandler`;
5. receives `ExecutionResult` objects and applies completed `Fill` objects atomically to `Portfolio`;
6. records portfolio equity for performance analysis.

The default timing convention is **close signal → close execution**: the strategy
can see the current bar close and `MarketExecution` fills at that same close.

## Features

- Standard OHLCV CSV input with `date,symbol,open,high,low,close,volume`.
- CSV files without `symbol` are accepted as a single generic asset.
- Single-asset and multi-asset portfolios.
- Strict signal semantics:
  - `BUY/SELL + quantity` trades the given quantity.
  - `TARGET + target_weight` rebalances to the given equity weight.
  - `HOLD` carries neither quantity nor weight.
- Separate Order and Fill lifecycles.
- MARKET execution and proportional commission model.
- MARKET and deterministic OHLC bar-based LIMIT execution.
- Atomic Fill batches prevent partial portfolio updates.
- Return, Sharpe, drawdown, volatility, and turnover metrics.
- Sortino, Calmar, win rate, and profit factor metrics with finite edge-case outputs.
- Read-only portfolio risk analytics: gross exposure, net exposure, concentration, and cash ratio.
- Buy-and-hold benchmark, Markdown report, equity chart, and drawdown chart.

## Installation

```bash
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

On macOS or Linux, use `.venv/bin/python` instead.

## Usage example

Run the default single-asset CSV:

```bash
python main.py
```

Run the included multi-asset CSV:

```bash
python main.py --data data/multi_stock_sample.csv
```

Both commands write `report/backtest_report.md`, `report/equity_curve.png`, and
`report/drawdown_curve.png`.

## Example strategies

The `examples/` directory contains buy-and-hold, moving-average, target-weight,
and equal-weight portfolio examples. They demonstrate the public Strategy and
Signal interfaces only; they are not a built-in strategy library and never create
orders or access Portfolio.

## Performance metrics

Reports include total and annual return, volatility, Sharpe, maximum drawdown,
turnover, Sortino, Calmar, win rate, and profit factor. Performance functions only
consume equity curves, turnover records, and optional Fill records.

## Risk analytics

The `risk` package calculates gross exposure, net exposure, position concentration,
and cash ratio from positions, prices, equity, and cash. It is analytics-only: it
cannot generate signals, orders, or alter a portfolio.

## Configuration

Framework runtime settings can be loaded from YAML without coupling strategy
parameters into the engine:

```bash
python main.py --config config/default.yaml
```

Supported settings are initial cash, commission rate, slippage, benchmark flag,
and the execution type. MARKET is the only implemented execution type.

## Logging

The CLI uses Python standard logging at INFO level. It records data loading,
backtest start/completion, processed events, aggregate orders/fills, and report
generation without emitting a message for every bar.

## Order lifecycle

`ExecutionResult` records an immutable Order, its `OrderStatus`, zero or more
Fills, and an optional reason. Statuses are CREATED, FILLED, REJECTED, CANCELLED,
and PENDING. MARKET orders fill immediately or are rejected; untouched LIMIT
orders remain pending and are retried on later MarketEvents. `cancel_order()`
provides simple cancellation without introducing an order-management system.

BUY LIMIT fills when `low <= limit_price` at `min(limit_price, open)`. SELL LIMIT
fills when `high >= limit_price` at `max(limit_price, open)`. Slippage is applied
through `FixedSlippage` or `PercentageSlippage`; commission is provided by
`PercentageCommission` or `MinimumCommission`.

## Liquidity and partial fills

Liquidity constraints are disabled by default. `VolumeParticipationModel(rate)`
limits one order's fill on each bar to `bar volume × rate`. Execution first checks
price eligibility, then determines liquidity quantity, applies slippage to price,
calculates commission on the actual filled quantity, and finally creates the Fill.

Partial fills never mutate the immutable original Order. `PendingOrderState` keeps
the original order, remaining quantity, and accumulated fills. GTC remains pending
across MarketEvents; DAY may continue across bars on its creation date and cancels
the remainder at day end; IOC fills immediately available quantity and cancels the
remainder. Missing volume is REJECTED when a liquidity model is enabled and ignored
when liquidity constraints are disabled.

## Round-trip trades

The metrics layer reconstructs long-only `RoundTrip` records from Fill sequences.
A RoundTrip is emitted only after a position is fully closed and contains entry/
exit times and prices, quantity, gross P&L, commission, net P&L, and return.
Win rate and profit factor prefer these completed RoundTrips; open positions do
not affect either metric.

## Short selling and leverage

Portfolio supports signed positions when `portfolio.allow_short` is enabled.
Short sales increase cash and create negative market value; buy orders cover the
short. Total equity remains `cash + net position market value`.

Account configuration defaults to long-only and 1x gross leverage:

```yaml
portfolio:
  allow_short: false
  max_gross_leverage: 1.0
```

Gross leverage is `(long exposure + short exposure) / equity`; net exposure is
`(long exposure - short exposure) / equity`. Negative TARGET weights are accepted
only by short-enabled accounts, and target feasibility uses the sum of absolute
weights. Fill batches are simulated transactionally and rejected without partial
account changes when short permission or leverage constraints fail.

RoundTrip reconstruction supports LONG and SHORT trades, partial entries/exits,
and fills that cross through zero. Crossing zero closes one side and opens a new
trip on the other side. Borrow cost, borrow availability, maintenance margin, and
optional forced liquidation are described below; all remain disabled or permissive
by default for backward-compatible runs.

## Margin, borrow cost, and liquidation

Margin accounts expose `initial_margin_rate`, `maintenance_margin_rate`, and
`enable_margin_call`. Initial margin is checked transactionally after each Fill
batch: equity must cover `gross exposure value × initial margin rate`. Maintenance
margin is read from current marked prices, with `margin_ratio = equity / gross
exposure value`; an empty account returns a stable zero ratio.

Borrow cost is separate from execution commission. `PercentageBorrowCost` accrues
`absolute short market value × annual rate × days / 365` between MarketEvents and
debits Portfolio cash. Only actually filled negative positions accrue cost;
pending quantities and covered shorts do not. `UnlimitedBorrowAvailability` is
the default, while `StaticBorrowAvailability` caps short quantity per symbol.

When automatic margin calls are disabled, maintenance violations emit a warning.
When enabled, `ReduceGrossExposureLiquidation` creates orders for the largest
absolute positions first. Those orders still pass through Order → Execution →
Fill → Portfolio and are recorded separately as `liquidation_orders` and
`liquidation_fills`; the policy never mutates positions directly.

The framework does not implement portfolio margin, cross margin, real broker
margin rules, stock-loan locate workflows, dynamic borrow rates, recall risk, or
exchange-specific short-sale rules.

The framework does not simulate an order book, queue position, exchange matching,
hidden liquidity, or a market-impact model. Partial fills are deterministic bar-
volume participation, not exchange-level matching.

## Non-goals

- Data crawler
- Factor research system
- Machine-learning platform
- Live-trading system

## Project structure

```text
benchmark/   benchmark equity-curve calculation
config/      YAML runtime configuration and loader
data/        loading, validation, DataFeed, and MarketEvent
engine/      orchestration, signals-to-orders, orders, and framework exceptions
execution/   execution results, Fill, order lifecycle, costs, liquidity, and execution
portfolio/   signed positions, margin constraints, valuation, and atomic accounting
strategy/    strategy interface, Signal, Action, and StrategyContext
metrics/     equity-curve metrics and long/short RoundTrip reconstruction
report/      Markdown and chart rendering
risk/        read-only analytics and liquidation order policy
examples/    isolated integration examples
tests/       framework and end-to-end validation
main.py      unchanged command-line entry point
```

## Testing

```bash
python -m pytest
python -m compileall .
```

The tests cover interface boundaries, invalid signals, multi-asset target weights,
atomic accounting, history isolation, execution timing, and the full pipeline.
