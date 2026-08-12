from __future__ import annotations

from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.ticker as ticker
import pandas as pd


def save_equity_curve_plot(
    strategy_curve: pd.DataFrame,
    benchmark_curve: pd.DataFrame | None,
    output_path: Path,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(strategy_curve["date"], strategy_curve["equity"], label="Strategy Equity", linewidth=2)
    if benchmark_curve is not None and not benchmark_curve.empty:
        ax.plot(benchmark_curve["date"], benchmark_curve["equity"], label="Benchmark Equity", linewidth=2, linestyle="--")
    ax.set_title("Strategy vs Benchmark Equity Curve")
    ax.set_xlabel("Date")
    ax.set_ylabel("Equity")
    ax.legend()
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)


def save_drawdown_curve_plot(equity_curve: pd.DataFrame, output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    equity = equity_curve["equity"].astype(float)
    running_max = equity.cummax()
    drawdown = equity / running_max - 1.0

    fig, ax = plt.subplots(figsize=(10, 6))
    ax.plot(equity_curve["date"], drawdown, label="Drawdown", color="tab:red", linewidth=2)
    ax.set_title("Drawdown Curve")
    ax.set_xlabel("Date")
    ax.set_ylabel("Drawdown")
    ax.yaxis.set_major_formatter(ticker.FuncFormatter(lambda x, _: f"{x * 100:.1f}%"))
    ax.grid(True, linestyle="--", alpha=0.4)
    fig.tight_layout()
    fig.savefig(output_path, dpi=150)
    plt.close(fig)
