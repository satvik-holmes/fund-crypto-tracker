"""
api.py - everything that talks to the internet lives here.

Two free, public data sources are used (no API key or sign-up needed):

1. MFAPI (https://www.mfapi.in) - daily NAV history of every Indian mutual
   fund scheme, based on AMFI data.
2. CoinGecko public API (https://www.coingecko.com/en/api) - crypto prices.
   The keyless tier is rate limited (roughly 5-30 calls a minute, it changes
   with server load) and gives at most about 1 year of history.

Every function returns plain Python objects or pandas DataFrames, so the
rest of the app never has to care about URLs or JSON shapes. Caching is done
in app.py with Streamlit's cache, which keeps this file easy to test.
"""

from __future__ import annotations

import time

import pandas as pd
import requests

MFAPI_BASE = "https://api.mfapi.in"
COINGECKO_BASE = "https://api.coingecko.com/api/v3"

# Seconds to wait for a server before giving up.
TIMEOUT = 15

# One shared Session re-uses the network connection, which is faster.
_session = requests.Session()
_session.headers.update({"User-Agent": "fund-crypto-tracker (student project)"})


class ApiError(Exception):
    """Raised with a short, human-friendly message when a request fails."""


def _get_json(url: str, params: dict | None = None, retries: int = 3):
    """
    GET a URL and return the parsed JSON.

    Retries with exponential backoff (1s, 2s, 4s ...) when the server says
    "too many requests" (HTTP 429) or has a temporary error (HTTP 5xx).
    Any other problem becomes an ApiError with a readable message.
    """
    wait = 1.0
    for attempt in range(retries):
        try:
            resp = _session.get(url, params=params, timeout=TIMEOUT)
        except requests.RequestException as exc:  # no internet, DNS, timeout...
            if attempt == retries - 1:
                raise ApiError(f"Could not reach the server ({exc.__class__.__name__}).") from exc
            time.sleep(wait)
            wait *= 2
            continue

        if resp.status_code == 429 or resp.status_code >= 500:
            if attempt == retries - 1:
                if resp.status_code == 429:
                    raise ApiError("Rate limit reached. Please wait a minute and try again.")
                raise ApiError(f"The data server had a problem (HTTP {resp.status_code}).")
            # Respect the server's Retry-After header when it sends one.
            retry_after = resp.headers.get("Retry-After")
            time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else wait)
            wait *= 2
            continue

        if resp.status_code != 200:
            raise ApiError(f"Request failed (HTTP {resp.status_code}).")

        try:
            return resp.json()
        except ValueError as exc:
            raise ApiError("The server sent data that is not valid JSON.") from exc

    raise ApiError("Request failed after several tries.")  # pragma: no cover


# --------------------------------------------------------------------------
# Mutual funds (MFAPI)
# --------------------------------------------------------------------------

def search_funds(query: str, limit: int = 25) -> list[dict]:
    """Search funds by name. Returns [{"code": 122639, "name": "..."}, ...]."""
    query = query.strip()
    if len(query) < 3:
        return []
    data = _get_json(f"{MFAPI_BASE}/mf/search", params={"q": query})
    results = [{"code": int(item["schemeCode"]), "name": item["schemeName"]} for item in data]
    return results[:limit]


def fund_history(scheme_code: int) -> tuple[str, pd.Series]:
    """
    Full NAV history of one fund.

    Returns (fund_name, series) where series is indexed by date (oldest
    first) and holds the NAV as a float.
    """
    data = _get_json(f"{MFAPI_BASE}/mf/{int(scheme_code)}")
    rows = data.get("data") or []
    if not rows:
        raise ApiError(f"No NAV data found for scheme code {scheme_code}.")

    df = pd.DataFrame(rows)
    # MFAPI dates look like "15-03-2024" (day-month-year).
    df["date"] = pd.to_datetime(df["date"], format="%d-%m-%Y", errors="coerce")
    df["nav"] = pd.to_numeric(df["nav"], errors="coerce")
    df = df.dropna().query("nav > 0")  # drop broken rows and zero NAVs

    series = df.set_index("date")["nav"].sort_index()
    series = series[~series.index.duplicated(keep="last")]
    series.name = "price"
    name = (data.get("meta") or {}).get("scheme_name") or f"Scheme {scheme_code}"
    return name, series


# --------------------------------------------------------------------------
# Crypto (CoinGecko)
# --------------------------------------------------------------------------

def search_coins(query: str, limit: int = 15) -> list[dict]:
    """Search coins by name or symbol. Returns [{"id": "bitcoin", "name": "Bitcoin (BTC)"}, ...]."""
    query = query.strip()
    if len(query) < 2:
        return []
    data = _get_json(f"{COINGECKO_BASE}/search", params={"query": query})
    coins = data.get("coins") or []
    return [
        {"id": c["id"], "name": f'{c["name"]} ({c.get("symbol", "").upper()})'}
        for c in coins[:limit]
    ]


def coin_history(coin_id: str, currency: str = "inr", days: int = 365) -> pd.Series:
    """
    Daily price history of one coin (the free API allows up to ~365 days).

    The last point is the current price, so the series is "live".
    """
    data = _get_json(
        f"{COINGECKO_BASE}/coins/{coin_id}/market_chart",
        params={"vs_currency": currency, "days": days, "interval": "daily"},
    )
    prices = data.get("prices") or []
    if not prices:
        raise ApiError(f"No price data found for '{coin_id}'.")

    df = pd.DataFrame(prices, columns=["ts", "price"])
    # Timestamps come in milliseconds since 1970 (UTC).
    df["date"] = pd.to_datetime(df["ts"], unit="ms").dt.normalize()
    series = df.groupby("date")["price"].last()  # one value per day
    series.name = "price"
    return series


def coin_quotes(coin_ids: list[str], currency: str = "inr") -> dict[str, dict]:
    """
    Live price and 24h change for many coins in ONE request (saves rate limit).

    Returns {"bitcoin": {"name": "Bitcoin (BTC)", "price": ..., "change_24h": ...}, ...}.
    """
    if not coin_ids:
        return {}
    data = _get_json(
        f"{COINGECKO_BASE}/coins/markets",
        params={"vs_currency": currency, "ids": ",".join(coin_ids)},
    )
    return {
        c["id"]: {
            "name": f'{c["name"]} ({c.get("symbol", "").upper()})',
            "price": c.get("current_price"),
            "change_24h": c.get("price_change_percentage_24h"),
        }
        for c in data
    }
