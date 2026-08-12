from __future__ import annotations

import pandas as pd


class BuyAndHoldBenchmark:
    """Equal-allocation buy-and-hold reference for one or many symbols."""

    def __init__(self, data: pd.DataFrame, initial_cash: float = 100_000.0):
        if data is None or data.empty:
            raise ValueError("benchmark data cannot be empty")
        self.data = data.copy().sort_values(["date", "symbol"])
        self.initial_cash = float(initial_cash)

    def run(self) -> pd.DataFrame:
        prices = self.data.pivot(index="date", columns="symbol", values="close").sort_index().ffill()
        first = prices.iloc[0].dropna()
        allocation = self.initial_cash / len(first)
        quantities = {symbol: allocation / float(price) for symbol, price in first.items()}
        rows = []
        for timestamp, values in prices.iterrows():
            equity = sum(quantities[symbol] * float(values[symbol]) for symbol in quantities)
            rows.append({"date": timestamp, "equity": equity})
        return pd.DataFrame(rows)
