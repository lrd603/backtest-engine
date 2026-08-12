"""Public engine API, loaded lazily to keep domain packages acyclic."""

__all__ = ["BacktestEngine", "Order", "OrderType", "TimeInForce", "OrderGenerator", "Portfolio", "TradingCost"]


def __getattr__(name):
    if name == "BacktestEngine":
        from engine.backtest import BacktestEngine
        return BacktestEngine
    if name in {"Order", "OrderType", "TimeInForce"}:
        from engine.order import Order, OrderType, TimeInForce
        return {"Order": Order, "OrderType": OrderType, "TimeInForce": TimeInForce}[name]
    if name == "OrderGenerator":
        from engine.order_generator import OrderGenerator
        return OrderGenerator
    if name == "Portfolio":
        from portfolio.portfolio import Portfolio
        return Portfolio
    if name == "TradingCost":
        from execution.cost import TradingCost
        return TradingCost
    raise AttributeError(name)
