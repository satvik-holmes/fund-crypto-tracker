"""
Tests for tracker/api.py that never touch the internet: the network call is
replaced ("mocked") with a fake that returns sample JSON shaped like the real
APIs' answers.
"""

import pytest

from tracker import api


class FakeResponse:
    def __init__(self, payload, status=200, headers=None):
        self._payload = payload
        self.status_code = status
        self.headers = headers or {}

    def json(self):
        return self._payload


@pytest.fixture
def fake_get(monkeypatch):
    """Lets each test queue up the responses the 'server' will send."""
    queue = []
    calls = []

    def _get(url, params=None, timeout=None):
        calls.append((url, params))
        return queue.pop(0)

    monkeypatch.setattr(api._session, "get", _get)
    monkeypatch.setattr(api.time, "sleep", lambda s: None)  # don't really wait in tests
    return queue, calls


def test_search_funds(fake_get):
    queue, calls = fake_get
    queue.append(FakeResponse([{"schemeCode": 122639, "schemeName": "Some Flexi Cap Fund - Direct Plan - Growth"}]))
    results = api.search_funds("flexi cap")
    assert results == [{"code": 122639, "name": "Some Flexi Cap Fund - Direct Plan - Growth"}]
    assert calls[0][1] == {"q": "flexi cap"}


def test_search_funds_short_query_skips_network(fake_get):
    queue, calls = fake_get
    assert api.search_funds("ab") == []
    assert calls == []


def test_fund_history_parses_and_sorts(fake_get):
    queue, _ = fake_get
    queue.append(FakeResponse({
        "meta": {"scheme_name": "Test Fund"},
        "data": [
            {"date": "15-03-2024", "nav": "12.50"},
            {"date": "14-03-2024", "nav": "12.00"},
            {"date": "13-03-2024", "nav": "0.0"},     # broken row, should be dropped
            {"date": "bad-date", "nav": "11.0"},      # broken row, should be dropped
        ],
        "status": "SUCCESS",
    }))
    name, series = api.fund_history(1)
    assert name == "Test Fund"
    assert list(series.values) == [12.0, 12.5]          # oldest first
    assert str(series.index[0].date()) == "2024-03-14"


def test_coin_history(fake_get):
    queue, _ = fake_get
    day = 86_400_000
    queue.append(FakeResponse({"prices": [[0, 100.0], [day, 110.0], [day + 3_600_000, 111.0]]}))
    series = api.coin_history("bitcoin")
    assert list(series.values) == [100.0, 111.0]  # one value per day, latest wins


def test_coin_quotes(fake_get):
    queue, calls = fake_get
    queue.append(FakeResponse([{"id": "bitcoin", "name": "Bitcoin", "symbol": "btc",
                                "current_price": 5_000_000, "price_change_percentage_24h": -2.5}]))
    quotes = api.coin_quotes(["bitcoin", "ethereum"])
    assert quotes["bitcoin"]["name"] == "Bitcoin (BTC)"
    assert quotes["bitcoin"]["change_24h"] == -2.5
    assert calls[0][1]["ids"] == "bitcoin,ethereum"  # one request for many coins


def test_retries_on_rate_limit_then_succeeds(fake_get):
    queue, calls = fake_get
    queue.extend([FakeResponse({}, status=429), FakeResponse({"coins": []})])
    assert api.search_coins("sol") == []
    assert len(calls) == 2


def test_rate_limit_gives_friendly_error(fake_get):
    queue, _ = fake_get
    queue.extend([FakeResponse({}, status=429)] * 3)
    with pytest.raises(api.ApiError, match="Rate limit"):
        api.search_coins("sol")


def test_not_found_raises(fake_get):
    queue, _ = fake_get
    queue.append(FakeResponse({}, status=404))
    with pytest.raises(api.ApiError):
        api.coin_history("not-a-coin")
