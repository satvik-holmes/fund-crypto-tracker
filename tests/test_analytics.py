"""Unit tests for the maths in tracker/analytics.py. Run with:  pytest"""

import math

import pandas as pd
import pytest

from tracker import analytics


def make_series(values, start="2020-01-01", freq="D"):
    return pd.Series(values, index=pd.date_range(start, periods=len(values), freq=freq), dtype=float)


def test_period_return_simple():
    # 100 -> 110 over 40 days: the 1M return looks back 1 month (to day 9, price 100)
    s = make_series([100] * 30 + [110] * 10)
    assert analytics.period_return(s, pd.DateOffset(months=1)) == pytest.approx(10.0)


def test_period_return_not_enough_history():
    s = make_series([100, 101, 102])
    assert analytics.period_return(s, pd.DateOffset(years=1)) is None


def test_price_on_or_before_skips_holidays():
    s = pd.Series([10.0, 12.0], index=pd.to_datetime(["2024-01-05", "2024-01-08"]))  # Fri, Mon
    assert analytics.price_on_or_before(s, pd.Timestamp("2024-01-07")) == 10.0  # Sunday -> Friday
    assert analytics.price_on_or_before(s, pd.Timestamp("2024-01-01")) is None


def test_cagr_doubling_in_two_years():
    s = pd.Series([100.0, 200.0], index=pd.to_datetime(["2020-01-01", "2022-01-01"]))
    # (200/100) ** (1/2) - 1 = 41.42%
    assert analytics.cagr(s) == pytest.approx((math.sqrt(2) - 1) * 100, rel=1e-3)


def test_cagr_needs_a_year():
    s = make_series([100, 120])
    assert analytics.cagr(s) is None


def test_big_moves_finds_both_directions():
    s = make_series([100, 101, 110, 99, 100])  # +1%, +8.9%, -10%, +1%
    moves = analytics.big_moves(s, threshold_pct=5)
    assert len(moves) == 2
    assert moves.iloc[0] > 0 and moves.iloc[1] < 0


def test_last_change():
    s = make_series([100, 105])
    assert analytics.last_change(s) == pytest.approx(5.0)
    assert analytics.last_change(make_series([100])) is None


def test_max_drawdown():
    s = make_series([100, 200, 150, 180, 120, 210])
    assert analytics.max_drawdown(s) == pytest.approx(-40.0)  # 200 -> 120


def test_normalise_starts_at_100():
    norm = analytics.normalise(make_series([50, 75, 100]))
    assert list(norm) == [100, 150, 200]


def test_clip_to_range():
    s = make_series(range(1, 401))
    assert len(analytics.clip_to_range(s, "Max")) == 400
    clipped = analytics.clip_to_range(s, "1M")
    assert clipped.index[0] >= s.index[-1] - pd.DateOffset(months=1)


def test_volatility_flat_series_is_zero():
    assert analytics.volatility(make_series([100] * 30), 252) == pytest.approx(0.0)


def test_summary_has_all_keys():
    s = make_series([100 + i * 0.1 for i in range(800)])
    row = analytics.summary(s, 365)
    for key in ["Latest", "1D %", "1M %", "6M %", "1Y %", "3Y %", "CAGR %", "Volatility %", "Max drawdown %"]:
        assert key in row
    assert row["3Y %"] is None  # only ~2.2 years of data
    assert row["CAGR %"] is not None
