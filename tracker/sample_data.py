"""
sample_data.py - made-up prices for "Demo mode".

Demo mode lets the app run with no internet (or when an API is down or
rate limited), which is handy for testing and for showing the app in an
interview. The numbers are generated, NOT real market data, and every name
says so.

Prices follow a random walk with a small upward drift, generated from a
fixed seed so the same demo data appears every time.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# id -> (display name, start price, yearly drift, daily volatility, years of history)
DEMO_FUNDS = {
    900001: ("Demo Flexi Cap Fund - Growth (sample data)", 10.0, 0.15, 0.010, 8),
    900002: ("Demo Nifty Index Fund - Growth (sample data)", 10.0, 0.12, 0.009, 6),
    900003: ("Demo Short Duration Debt Fund - Growth (sample data)", 10.0, 0.07, 0.0015, 10),
}
DEMO_COINS = {
    "demo-coin-a": ("Demo Coin A (sample data)", 4_000_000.0, 0.40, 0.030),
    "demo-coin-b": ("Demo Coin B (sample data)", 200_000.0, 0.25, 0.040),
    "demo-coin-c": ("Demo Coin C (sample data)", 15_000.0, 0.10, 0.055),
}


def _random_walk(seed: int, start_price: float, drift: float, vol: float, dates: pd.DatetimeIndex) -> pd.Series:
    rng = np.random.default_rng(seed)
    steps = rng.normal(drift / 252, vol, len(dates))
    # Sprinkle in a few big jumps so the "big move" flags have something to show.
    jumps = rng.choice(len(dates), size=max(1, len(dates) // 120), replace=False)
    steps[jumps] += rng.choice([-1, 1], size=len(jumps)) * vol * 4
    steps[-1] = vol * 3.5  # make the latest day a big move too
    prices = start_price * np.exp(np.cumsum(steps))
    return pd.Series(prices, index=dates, name="price")


def search_funds(query: str) -> list[dict]:
    q = query.lower().strip()
    return [{"code": code, "name": v[0]} for code, v in DEMO_FUNDS.items() if q in v[0].lower()]


def search_coins(query: str) -> list[dict]:
    q = query.lower().strip()
    return [{"id": cid, "name": v[0]} for cid, v in DEMO_COINS.items() if q in v[0].lower()]


def fund_history(code: int) -> tuple[str, pd.Series]:
    name, start, drift, vol, years = DEMO_FUNDS[int(code)]
    end = pd.Timestamp.today().normalize()
    dates = pd.bdate_range(end - pd.DateOffset(years=years), end)  # weekdays only, like a real fund
    return name, _random_walk(int(code), start, drift, vol, dates)


def coin_history(coin_id: str, currency: str = "inr", days: int = 365) -> pd.Series:
    name, start, drift, vol = DEMO_COINS[coin_id]
    end = pd.Timestamp.today().normalize()
    dates = pd.date_range(end - pd.Timedelta(days=days), end)  # every day, like crypto
    scale = 1.0 if currency == "inr" else 1 / 85  # rough INR -> USD for the demo
    return _random_walk(sum(map(ord, coin_id)), start * scale, drift, vol, dates)


def coin_quotes(coin_ids: list[str], currency: str = "inr") -> dict[str, dict]:
    out = {}
    for cid in coin_ids:
        if cid in DEMO_COINS:
            s = coin_history(cid, currency)
            out[cid] = {
                "name": DEMO_COINS[cid][0],
                "price": float(s.iloc[-1]),
                "change_24h": float((s.iloc[-1] / s.iloc[-2] - 1) * 100),
            }
    return out
