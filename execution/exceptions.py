from engine.exceptions import BacktestError


class ExecutionError(BacktestError):
    """Raised when an execution handler cannot produce a valid Fill."""
