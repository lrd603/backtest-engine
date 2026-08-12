from __future__ import annotations


def generate_markdown_report(metrics: dict[str, float], strategy_name: str = "Strategy",
                             start_date: object = None, end_date: object = None,
                             trade_count: int = 0,
                             risk_metrics: dict[str, float] | None = None) -> str:
    """Render the framework's market-independent performance summary."""
    return f"""# Backtest Report

- Strategy: {strategy_name}
- Period: {start_date if start_date is not None else 'N/A'} to {end_date if end_date is not None else 'N/A'}
- Return: {metrics.get('return', 0.0):.2%}
- Annual Return: {metrics.get('annual_return', 0.0):.2%}
- Sharpe: {metrics.get('sharpe', 0.0):.4f}
- Drawdown: {metrics.get('drawdown', 0.0):.2%}
- Volatility: {metrics.get('volatility', 0.0):.2%}
- Turnover: {metrics.get('turnover', 0.0):.4f}
- Sortino: {metrics.get('sortino', 0.0):.4f}
- Calmar: {metrics.get('calmar', 0.0):.4f}
- Win Rate: {metrics.get('win_rate', 0.0):.2%}
- Profit Factor: {metrics.get('profit_factor', 0.0):.4f}
- Long Trades: {metrics.get('long_trade_count', 0.0):.0f}
- Short Trades: {metrics.get('short_trade_count', 0.0):.0f}
- Trades: {trade_count}

## Portfolio Risk Summary

- Long Exposure: {(risk_metrics or {}).get('long_exposure', 0.0):.2%}
- Short Exposure: {(risk_metrics or {}).get('short_exposure', 0.0):.2%}
- Gross Exposure: {(risk_metrics or {}).get('gross_exposure', 0.0):.2%}
- Net Exposure: {(risk_metrics or {}).get('net_exposure', 0.0):.2%}
- Position Concentration: {(risk_metrics or {}).get('position_concentration', 0.0):.2%}
- Cash Ratio: {(risk_metrics or {}).get('cash_ratio', 0.0):.2%}
- Borrow Cost: {(risk_metrics or {}).get('borrow_cost', 0.0):.2f}
- Margin Ratio: {(risk_metrics or {}).get('margin_ratio', 0.0):.4f}
- Gross Leverage: {(risk_metrics or {}).get('gross_leverage', 0.0):.4f}
- Maintenance Margin Required: {(risk_metrics or {}).get('maintenance_margin_required', 0.0):.2f}
- Leverage Headroom: {(risk_metrics or {}).get('leverage_headroom', 0.0):.4f}
- Margin Calls: {(risk_metrics or {}).get('margin_calls', 0.0):.0f}
- Forced Liquidations: {(risk_metrics or {}).get('forced_liquidations', 0.0):.0f}
"""
