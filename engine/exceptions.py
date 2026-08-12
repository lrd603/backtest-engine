class BacktestError(Exception):
    """Base exception for framework validation and processing errors."""


class InvalidSignalError(BacktestError, ValueError):
    pass


class InvalidOrderError(BacktestError, ValueError):
    pass


class InsufficientCashError(BacktestError, ValueError):
    pass


class InvalidMarketDataError(BacktestError, ValueError):
    pass
