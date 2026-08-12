from pathlib import Path

import pandas as pd

from data.validation import NUMERIC_COLUMNS, validate_market_data
from engine.exceptions import InvalidMarketDataError


class DataLoader:
    """CSV input adapter. DataFeed remains responsible for event delivery."""

    def load(self, path, default_symbol: str = "SINGLE_ASSET") -> pd.DataFrame:
        file_path = Path(path)
        if not file_path.is_file():
            raise FileNotFoundError(file_path)
        frame = pd.read_csv(file_path)
        missing = [column for column in ["date", *NUMERIC_COLUMNS] if column not in frame.columns]
        if missing:
            raise InvalidMarketDataError(f"market data missing columns: {missing}")
        if "symbol" not in frame.columns:
            frame["symbol"] = str(default_symbol)
        return validate_market_data(frame)


def load_market_data(path) -> pd.DataFrame:
    return DataLoader().load(path)
