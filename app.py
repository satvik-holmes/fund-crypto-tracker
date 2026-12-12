"""
Fund & Crypto Tracker - a Streamlit web app.

Track Indian mutual funds and cryptocurrencies in one watchlist:
live prices / NAVs, return tables, interactive charts, side-by-side
comparison and alerts for big daily moves.

Run it with:   streamlit run app.py

File layout
-----------
app.py                  the web page (this file): layout, widgets, charts
tracker/api.py          fetching data from MFAPI and CoinGecko
tracker/analytics.py    returns, CAGR, volatility, drawdown, big moves
tracker/sample_data.py  made-up data for the offline "Demo mode"
"""

from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tracker import analytics, api, sample_data

st.set_page_config(page_title="Fund & Crypto Tracker", page_icon="📈", layout="wide")

# Starting watchlist the first time someone opens the app.
DEFAULT_FUNDS = [122639, 120716]        # MFAPI scheme codes (a flexi cap and a Nifty 50 index fund)
DEFAULT_COINS = ["bitcoin", "ethereum"]  # CoinGecko coin ids
DEMO_DEFAULT_FUNDS = [900001, 900002]
DEMO_DEFAULT_COINS = ["demo-coin-a", "demo-coin-b"]

CURRENCY_SYMBOL = {"inr": "₹", "usd": "$"}
UP, DOWN = "#16a34a", "#dc2626"  # green and red used across charts


# ==========================================================================
# 1. Data loading, with caching
# ==========================================================================
# st.cache_data remembers a function's result for `ttl` seconds. Re-running
# the page (which Streamlit does on every click) then costs no network calls,
# which keeps the app fast and inside CoinGecko's free rate limit.

def source(demo: bool):
    """Pick the real API module or the offline sample-data module."""
    return sample_data if demo else api


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def cached_search_funds(query: str, demo: bool):
    return source(demo).search_funds(query)


@st.cache_data(ttl=24 * 3600, show_spinner=False)
def cached_search_coins(query: str, demo: bool):
    return source(demo).search_coins(query)


@st.cache_data(ttl=3 * 3600, show_spinner=False)  # NAVs change once a day
def cached_fund_history(code: int, demo: bool):
    return source(demo).fund_history(code)


@st.cache_data(ttl=15 * 60, show_spinner=False)
def cached_coin_history(coin_id: str, currency: str, demo: bool):
    return source(demo).coin_history(coin_id, currency)


@st.cache_data(ttl=2 * 60, show_spinner=False)  # live prices: refresh every 2 minutes
def cached_coin_quotes(coin_ids: tuple, currency: str, demo: bool):
    return source(demo).coin_quotes(list(coin_ids), currency)


# ==========================================================================
# 2. Watchlist state (kept in the URL so it survives a refresh)
# ==========================================================================
# The watchlist is stored in the page address, e.g.
#   ?funds=122639,120716&coins=bitcoin,ethereum
# so a user can bookmark or share their exact watchlist.

def read_watchlist(demo: bool) -> tuple[list[int], list[str]]:
    qp = st.query_params
    if "funds" not in qp and "coins" not in qp:
        return (DEMO_DEFAULT_FUNDS, DEMO_DEFAULT_COINS) if demo else (DEFAULT_FUNDS, DEFAULT_COINS)
    funds = [int(x) for x in qp.get("funds", "").split(",") if x.strip().isdigit()]
    coins = [x.strip() for x in qp.get("coins", "").split(",") if x.strip()]
    return funds, coins


def write_watchlist(funds: list[int], coins: list[str]) -> None:
    st.query_params["funds"] = ",".join(map(str, funds))
    st.query_params["coins"] = ",".join(coins)


# ==========================================================================
# 3. Sidebar: settings and "add to watchlist"
# ==========================================================================

st.sidebar.title("⚙️ Settings")

demo = st.sidebar.toggle(
    "Demo mode (offline sample data)",
    value=False,
    help="Uses made-up prices instead of live APIs. Handy with no internet or when an API is rate limited.",
)
# Switching between live and demo data starts a fresh watchlist.
if st.session_state.get("last_demo") is not None and st.session_state["last_demo"] != demo:
    st.query_params.clear()
st.session_state["last_demo"] = demo

currency = st.sidebar.segmented_control(
    "Crypto prices in", options=["inr", "usd"], default="inr",
    format_func=str.upper, required=True,
)
fund_threshold = st.sidebar.slider("Flag fund moves bigger than (%)", 0.5, 10.0, 2.0, 0.5)
coin_threshold = st.sidebar.slider("Flag crypto moves bigger than (%)", 1.0, 30.0, 5.0, 0.5)

funds, coins = read_watchlist(demo)

st.sidebar.divider()
st.sidebar.subheader("➕ Add to watchlist")
add_kind = st.sidebar.radio("Type", ["Mutual fund", "Crypto"], horizontal=True)

if add_kind == "Mutual fund":
    query = st.sidebar.text_input("Search funds", placeholder="e.g. parag parikh, nifty 50 index")
    if query:
        try:
            results = cached_search_funds(query, demo)
        except api.ApiError as e:
            st.sidebar.error(str(e))
            results = []
        if results:
            choice = st.sidebar.selectbox(
                f"{len(results)} matches", results, format_func=lambda r: r["name"],
                help="Tip: 'Direct' plans have lower fees than 'Regular' plans.",
            )
            if st.sidebar.button("Add fund", type="primary", width="stretch"):
                if choice["code"] not in funds:
                    write_watchlist(funds + [choice["code"]], coins)
                st.rerun()
        else:
            st.sidebar.caption("No funds found. Try fewer words.")
else:
    query = st.sidebar.text_input("Search coins", placeholder="e.g. solana, doge")
    if query:
        try:
            results = cached_search_coins(query, demo)
        except api.ApiError as e:
            st.sidebar.error(str(e))
            results = []
        if results:
            choice = st.sidebar.selectbox(f"{len(results)} matches", results, format_func=lambda r: r["name"])
            if st.sidebar.button("Add coin", type="primary", width="stretch"):
                if choice["id"] not in coins:
                    write_watchlist(funds, coins + [choice["id"]])
                st.rerun()
        else:
            st.sidebar.caption("No coins found.")


# ==========================================================================
# 4. Load every asset on the watchlist
# ==========================================================================
# Each asset becomes a small dict: kind, id, name, price series, 1-day change.
# One failing asset shows a warning instead of breaking the whole page.

assets: list[dict] = []
errors: list[str] = []

with st.spinner("Fetching latest prices..."):
    for code in funds:
        try:
            name, series = cached_fund_history(code, demo)
            assets.append({
                "kind": "Fund", "id": code, "name": name, "series": series,
                "change_1d": analytics.last_change(series), "threshold": fund_threshold,
                "periods_per_year": analytics.TRADING_DAYS_PER_YEAR, "symbol": "₹",
            })
        except (api.ApiError, KeyError) as e:
            errors.append(f"Fund {code}: {e}")

    if coins:
        try:
            quotes = cached_coin_quotes(tuple(coins), currency, demo)
        except api.ApiError as e:
            quotes = {}
            errors.append(f"Live crypto prices: {e} (using chart data instead)")

        for coin_id in coins:
            try:
                series = cached_coin_history(coin_id, currency, demo).copy()
                quote = quotes.get(coin_id, {})
                # Use the live quote as today's price when we have one.
                if quote.get("price"):
                    series.iloc[-1] = quote["price"]
                change = quote.get("change_24h")
                assets.append({
                    "kind": "Crypto", "id": coin_id, "name": quote.get("name") or coin_id.title(),
                    "series": series,
                    "change_1d": change if change is not None else analytics.last_change(series),
                    "threshold": coin_threshold,
                    "periods_per_year": analytics.CRYPTO_DAYS_PER_YEAR,
                    "symbol": CURRENCY_SYMBOL[currency],
                })
            except (api.ApiError, KeyError) as e:
                errors.append(f"Coin '{coin_id}': {e}")

# Watchlist editor in the sidebar (needs the names, so it comes after loading).
if assets:
    st.sidebar.divider()
    st.sidebar.subheader("📋 Your watchlist")
    for a in assets:
        col_name, col_btn = st.sidebar.columns([5, 1])
        col_name.caption(f"{'🏦' if a['kind'] == 'Fund' else '🪙'} {a['name']}")
        if col_btn.button("✕", key=f"rm-{a['id']}", help="Remove"):
            write_watchlist([f for f in funds if f != a["id"]], [c for c in coins if c != a["id"]])
            st.rerun()
if st.sidebar.button("↺ Reset to the starting watchlist", type="tertiary"):
    st.query_params.clear()
    st.rerun()


# ==========================================================================
# 5. Main page
# ==========================================================================

st.title("📈 Fund & Crypto Tracker")
st.caption(
    "Live Indian mutual fund NAVs and crypto prices, returns, comparisons and big-move alerts. "
    + ("**Demo mode: the numbers below are made up.**" if demo else "")
)

for msg in errors:
    st.warning(msg, icon="⚠️")

if not assets:
    st.info("Your watchlist is empty. Search for a fund or coin in the sidebar to add one.")
    st.stop()


def fmt_price(value: float, symbol: str) -> str:
    """₹1,234.56 for normal prices, more decimals for very small coin prices."""
    return f"{symbol}{value:,.2f}" if value >= 1 else f"{symbol}{value:,.6f}"


# ---- 5a. Alerts for big moves today --------------------------------------
movers = [a for a in assets if a["change_1d"] is not None and abs(a["change_1d"]) >= a["threshold"]]
if movers:
    lines = [
        f"{'🟢 ▲' if a['change_1d'] > 0 else '🔴 ▼'} **{a['name']}** moved "
        f"**{a['change_1d']:+.2f}%** in the last day (your alert level: {a['threshold']}%)"
        for a in sorted(movers, key=lambda a: -abs(a["change_1d"]))
    ]
    st.error("🚨 **Big moves**\n\n" + "\n\n".join(lines))
else:
    st.success("✅ No big moves today: everything on your watchlist is within your alert levels.")

tab_overview, tab_chart, tab_compare, tab_history = st.tabs(
    ["📊 Overview", "📉 Chart", "⚖️ Compare", "🚨 Big-move history"]
)

# ---- 5b. Overview table --------------------------------------------------
with tab_overview:
    rows = []
    for a in assets:
        s = analytics.summary(a["series"], a["periods_per_year"])
        s["1D %"] = a["change_1d"]
        big = s["1D %"] is not None and abs(s["1D %"]) >= a["threshold"]
        rows.append({
            "Alert": "🚨" if big else "",
            "Type": a["kind"],
            "Name": a["name"],
            "Latest": fmt_price(s["Latest"], a["symbol"]),
            **{k: s[k] for k in ["1D %", "1M %", "6M %", "1Y %", "3Y %", "CAGR %", "Volatility %", "Max drawdown %"]},
            "As of": s["As of"],
            "Last 90 days": a["series"].iloc[-90:].round(4).tolist(),  # tiny sparkline
        })
    table = pd.DataFrame(rows)

    pct = lambda label, help_text=None: st.column_config.NumberColumn(label, format="%.2f%%", help=help_text)  # noqa: E731
    st.dataframe(
        table,
        hide_index=True,
        column_config={
            "Alert": st.column_config.TextColumn("", width="small"),
            "Name": st.column_config.TextColumn(width="large"),
            "1D %": pct("1D", "Change over the last trading day (24 hours for crypto)"),
            "1M %": pct("1M"), "6M %": pct("6M"), "1Y %": pct("1Y"), "3Y %": pct("3Y"),
            "CAGR %": pct("CAGR", "Compound yearly growth over all available history (needs 1 year+)"),
            "Volatility %": pct("Volatility (1Y)", "How much the price swings, annualised. Higher = riskier"),
            "Max drawdown %": pct("Max drawdown", "Biggest fall from a peak in the available history"),
            "Last 90 days": st.column_config.LineChartColumn("Last 90 days"),
        },
    )
    st.caption(
        "Blank cells mean there isn't enough history for that period. "
        "The free crypto API gives about 1 year of history, so 3Y and CAGR show for funds only."
    )

    # A quick bar chart of 1-year returns, best first.
    one_year = table.dropna(subset=["1Y %"]).sort_values("1Y %")
    if not one_year.empty:
        fig = go.Figure(go.Bar(
            x=one_year["1Y %"], y=one_year["Name"], orientation="h",
            marker_color=[UP if v >= 0 else DOWN for v in one_year["1Y %"]],
            text=[f"{v:+.1f}%" for v in one_year["1Y %"]], textposition="outside",
        ))
        fig.update_layout(title="1-year return", height=120 + 45 * len(one_year),
                          margin=dict(l=10, r=40, t=40, b=10), xaxis_ticksuffix="%")
        st.plotly_chart(fig)

# ---- 5c. Single-asset chart ----------------------------------------------
with tab_chart:
    names = [a["name"] for a in assets]
    left, right = st.columns([3, 2])
    picked = left.selectbox("Asset", names, key="chart_asset")
    range_label = right.segmented_control("Range", list(analytics.RANGES), default="1Y",
                                          required=True, key="chart_range")
    a = assets[names.index(picked)]
    full = a["series"]
    s = analytics.clip_to_range(full, range_label)

    range_ret = (s.iloc[-1] / s.iloc[0] - 1) * 100 if len(s) > 1 else None
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Latest", fmt_price(s.iloc[-1], a["symbol"]),
              f"{a['change_1d']:+.2f}% (1D)" if a["change_1d"] is not None else None)
    m2.metric(f"Return ({range_label})", f"{range_ret:+.2f}%" if range_ret is not None else "n/a")
    dd = analytics.max_drawdown(s)
    m3.metric(f"Max drawdown ({range_label})", f"{dd:.2f}%" if dd is not None else "n/a")
    m4.metric("Big moves in range", len(analytics.big_moves(s, a["threshold"])),
              help=f"Days that moved {a['threshold']}% or more")

    color = UP if range_ret is None or range_ret >= 0 else DOWN
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=s.index, y=s.values, mode="lines", name="Price",
                             line=dict(color=color, width=2),
                             hovertemplate="%{x|%d %b %Y}<br>" + a["symbol"] + "%{y:,.2f}<extra></extra>"))
    # Mark big-move days with triangles: green pointing up, red pointing down.
    moves = analytics.big_moves(s, a["threshold"])
    for direction, mask, symbol_name, c in [("Big rise", moves > 0, "triangle-up", UP),
                                            ("Big fall", moves < 0, "triangle-down", DOWN)]:
        days = moves[mask]
        if not days.empty:
            fig.add_trace(go.Scatter(
                x=days.index, y=s.loc[days.index], mode="markers", name=direction,
                marker=dict(symbol=symbol_name, size=11, color=c, line=dict(width=1, color="white")),
                customdata=days.values,
                hovertemplate="%{x|%d %b %Y}<br>%{customdata:+.2f}% in a day<extra></extra>",
            ))
    fig.update_layout(height=450, margin=dict(l=10, r=10, t=30, b=10), hovermode="x unified",
                      yaxis_title=f"Price ({a['symbol']})", legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig)

    if a["kind"] == "Crypto" and range_label in ("3Y", "5Y", "Max"):
        st.caption("The free CoinGecko API only gives about 1 year of crypto history.")

    st.download_button(
        "⬇️ Download this data (CSV)",
        s.rename("price").to_frame().to_csv().encode(),
        file_name=f"{a['id']}_{range_label}.csv", mime="text/csv",
    )

# ---- 5d. Compare ----------------------------------------------------------
with tab_compare:
    names = [a["name"] for a in assets]
    picked = st.multiselect("Pick 2 or more to compare", names, default=names[: min(3, len(names))])
    range_label = st.segmented_control("Range", list(analytics.RANGES), default="1Y",
                                       required=True, key="compare_range")

    if len(picked) < 2:
        st.info("Pick at least two assets to compare.")
    else:
        chosen = [assets[names.index(n)] for n in picked]
        clipped = {a["name"]: analytics.clip_to_range(a["series"], range_label) for a in chosen}
        # Start every line on the same day, so the comparison is fair.
        common_start = max(s.index[0] for s in clipped.values())
        fig = go.Figure()
        stats = []
        for a in chosen:
            s = clipped[a["name"]].loc[common_start:]
            norm = analytics.normalise(s)
            fig.add_trace(go.Scatter(x=norm.index, y=norm.values, mode="lines", name=a["name"],
                                     hovertemplate="%{x|%d %b %Y}: %{y:.1f}<extra>%{fullData.name}</extra>"))
            stats.append({
                "Name": a["name"],
                "Return %": (s.iloc[-1] / s.iloc[0] - 1) * 100 if len(s) > 1 else None,
                "Volatility %": analytics.volatility(s, a["periods_per_year"]),
                "Max drawdown %": analytics.max_drawdown(s),
            })
        fig.add_hline(y=100, line_dash="dot", line_color="gray")
        fig.update_layout(height=450, margin=dict(l=10, r=10, t=30, b=10),
                          yaxis_title="Value of 100 invested at start", hovermode="x unified",
                          legend=dict(orientation="h", y=1.1))
        st.plotly_chart(fig)
        st.caption(
            f"Every line starts at 100 on {common_start:%d %b %Y}. A line at 120 means +20% since then. "
            "Crypto is priced in " + currency.upper() + ", funds in INR."
        )
        st.dataframe(
            pd.DataFrame(stats).sort_values("Return %", ascending=False),
            hide_index=True,
            column_config={c: st.column_config.NumberColumn(format="%.2f%%")
                           for c in ["Return %", "Volatility %", "Max drawdown %"]},
        )

# ---- 5e. History of big moves --------------------------------------------
with tab_history:
    st.write("Every day in the last year when an asset moved more than your alert level.")
    events = []
    for a in assets:
        last_year = a["series"].loc[a["series"].index[-1] - pd.DateOffset(years=1):]
        for day, change in analytics.big_moves(last_year, a["threshold"]).items():
            events.append({"Date": day.date(), "Name": a["name"], "Type": a["kind"],
                           "Move": "▲ Up" if change > 0 else "▼ Down", "Change %": change})
    if events:
        hist = pd.DataFrame(events).sort_values("Date", ascending=False)
        c1, c2, c3 = st.columns(3)
        c1.metric("Big-move days", len(hist))
        c2.metric("Biggest rise", f"{hist['Change %'].max():+.2f}%")
        c3.metric("Biggest fall", f"{hist['Change %'].min():+.2f}%")
        st.dataframe(hist, hide_index=True,
                     column_config={"Change %": st.column_config.NumberColumn(format="%+.2f%%")})
    else:
        st.info("No big moves in the last year at your current alert levels.")

st.divider()
st.caption(
    "Data: [MFAPI](https://www.mfapi.in) (AMFI mutual fund NAVs) and the "
    "[CoinGecko](https://www.coingecko.com) public API. Fund NAVs update once a day; "
    "crypto prices refresh every few minutes. For learning only, not investment advice."
)
