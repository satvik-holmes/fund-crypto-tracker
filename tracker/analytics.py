"""
analytics.py - the maths. Pure functions on pandas Series, no internet and
no Streamlit, so every function here can be unit tested on its own.

A "price series" everywhere in this file means a pandas Series indexed by
date (oldest first) holding a price or NAV.
"""

from __future__ import annotations

import math

import pandas as pd

# Look-back windows used in the returns table, as (label, DateOffset).
PERIODS = {
    "1M": pd.DateOffset(months=1),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "3Y": pd.DateOffset(years=3),
}

# Chart ranges offered in the UI. None means "all available history".
RANGES = {
    "1M": pd.DateOffset(months=1),
    "3M": pd.DateOffset(months=3),
    "6M": pd.DateOffset(months=6),
    "1Y": pd.DateOffset(years=1),
    "3Y": pd.DateOffset(years=3),
    "5Y": pd.DateOffset(years=5),
    "Max": None,
}

TRADING_DAYS_PER_YEAR = 252  # used to annualise mutual fund volatility
CRYPTO_DAYS_PER_YEAR = 365   # crypto trades every day


def price_on_or_before(series: pd.Series, when: pd.Timestamp) -> float | None:
    """
    Price on a date, or on the last day before it (markets close on weekends
    and holidays, so the exact date may be missing). None if too early.
    """
    past = series.loc[:when]
    return None if past.empty else float(past.iloc[-1])


def period_return(series: pd.Series, offset: pd.DateOffset) -> float | None:
    """
    Simple return over a look-back window, as a percentage.

    Example: price 100 a year ago and 112 today -> 12.0
    Returns None if the series doesn't go back far enough.
    """
    if len(series) < 2:
        return None
    end_date = series.index[-1]
    start_date = end_date - offset
    if start_date < series.index[0]:
        return None  # not enough history for this window
    start = price_on_or_before(series, start_date)
    if not start:
        return None
    return (float(series.iloc[-1]) / start - 1) * 100


def cagr(series: pd.Series, min_years: float = 1.0) -> float | None:
    """
    Compound Annual Growth Rate over the whole series, as a percentage.

        CAGR = (end / start) ** (1 / years) - 1

    It answers: "what steady yearly growth would turn start into end?".
    Returns None for less than `min_years` of data, because annualising a
    few weeks of returns gives silly numbers.
    """
    if len(series) < 2:
        return None
    years = (series.index[-1] - series.index[0]).days / 365.25
    start, end = float(series.iloc[0]), float(series.iloc[-1])
    if years < min_years or start <= 0:
        return None
    return ((end / start) ** (1 / years) - 1) * 100


def daily_changes(series: pd.Series) -> pd.Series:
    """Percentage change from each data point to the next."""
    return series.pct_change().dropna() * 100


def last_change(series: pd.Series) -> float | None:
    """Change of the latest point versus the one before it, as a percentage."""
    changes = daily_changes(series)
    return None if changes.empty else float(changes.iloc[-1])


def big_moves(series: pd.Series, threshold_pct: float) -> pd.Series:
    """
    Days where the price moved up or down by at least `threshold_pct` percent.
    Returns the % change on those days (empty Series if none).
    """
    changes = daily_changes(series)
    return changes[changes.abs() >= threshold_pct]


def volatility(series: pd.Series, periods_per_year: int) -> float | None:
    """
    Annualised volatility (how much the price jumps around), as a percentage.
    Standard deviation of daily returns scaled by sqrt(periods per year).
    """
    changes = daily_changes(series)
    if len(changes) < 10:
        return None
    return float(changes.std() * math.sqrt(periods_per_year))


def max_drawdown(series: pd.Series) -> float | None:
    """
    Biggest fall from a previous peak, as a (negative) percentage.
    Example: peak 200 then a low of 150 -> -25.0
    """
    if len(series) < 2:
        return None
    running_peak = series.cummax()
    drawdown = (series / running_peak - 1) * 100
    return float(drawdown.min())


def clip_to_range(series: pd.Series, range_label: str) -> pd.Series:
    """Keep only the part of the series inside a chart range like '6M'."""
    offset = RANGES.get(range_label)
    if offset is None or series.empty:
        return series
    start = series.index[-1] - offset
    return series.loc[start:]


def normalise(series: pd.Series, base: float = 100.0) -> pd.Series:
    """
    Rescale a series so it starts at 100. This lets you compare a ₹50 fund
    with a ₹50,00,000 coin on one chart: both lines start at 100, so a line
    at 130 means +30% since the start of the range.
    """
    if series.empty:
        return series
    return series / float(series.iloc[0]) * base


def summary(series: pd.Series, periods_per_year: int) -> dict:
    """All the headline numbers for one asset, in one dictionary."""
    row = {
        "Latest": float(series.iloc[-1]) if len(series) else None,
        "As of": series.index[-1].date() if len(series) else None,
        "1D %": last_change(series),
    }
    for label, offset in PERIODS.items():
        row[f"{label} %"] = period_return(series, offset)
    row["CAGR %"] = cagr(series)
    row["Volatility %"] = volatility(series.loc[series.index[-1] - pd.DateOffset(years=1):], periods_per_year) if len(series) else None
    row["Max drawdown %"] = max_drawdown(series)
    return row
