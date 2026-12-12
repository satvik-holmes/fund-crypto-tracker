# 📈 Fund & Crypto Tracker

A web app that tracks **Indian mutual funds and cryptocurrencies in one watchlist**. It pulls live NAVs and prices from free public APIs, works out returns (1M, 6M, 1Y, 3Y, CAGR), draws interactive charts, compares assets side by side, and **flags big daily moves** with alerts you can tune.

Built with **Python, Streamlit, pandas and Plotly**.

> 🔗 **Live demo:** _add your Streamlit Cloud link here after deploying (see below)_

---

## ✨ Features

| | Feature | What it does |
|---|---|---|
| 🔎 | **Search & watchlist** | Search any Indian mutual fund scheme or any coin listed on CoinGecko and add them to one watchlist. The watchlist lives in the page URL, so you can bookmark or share it. |
| 📊 | **Returns table** | Latest price, 1-day change, 1M / 6M / 1Y / 3Y returns, CAGR, 1-year volatility and max drawdown for every asset, plus a 90-day sparkline. |
| 📉 | **Interactive charts** | Price/NAV history with range buttons (1M to Max). Days with big moves are marked with green ▲ and red ▼ triangles. Download the data as CSV. |
| ⚖️ | **Compare** | Put two or more funds and coins on one chart, all rescaled to start at 100 so very different prices compare fairly. |
| 🚨 | **Big-move alerts** | A banner flags any asset that moved more than your alert level today (separate levels for funds and crypto), plus a history of every big-move day in the past year. |
| 💱 | **INR or USD** | Crypto prices in rupees or dollars. |
| 🧪 | **Demo mode** | One switch runs the whole app on made-up sample data, with no internet. Useful when an API is down or rate limited. |
| 🛡️ | **Robust data layer** | Caching, timeouts, automatic retry with exponential backoff on rate limits, and friendly error messages. One broken asset never crashes the page. |

## 🖼️ Screenshots

_Add 2-3 screenshots here: run the app, screenshot the Overview, Chart and Compare tabs, save them in `docs/screenshots/` as `overview.png`, `chart.png` and `compare.png`, then delete this line and the `<!--` and `-->` lines below._

<!--
| Overview and alerts | Chart with big-move markers | Compare |
|---|---|---|
| ![Overview](docs/screenshots/overview.png) | ![Chart](docs/screenshots/chart.png) | ![Compare](docs/screenshots/compare.png) |
-->

## 🗂️ Project structure

```
fund-crypto-tracker/
├── app.py                  # The web page: sidebar, alerts, tabs, charts
├── tracker/
│   ├── api.py              # Fetches data from MFAPI and CoinGecko (retries, errors)
│   ├── analytics.py        # Returns, CAGR, volatility, drawdown, big moves
│   └── sample_data.py      # Made-up data for Demo mode
├── tests/                  # 21 automated tests (pytest), no internet needed
├── .streamlit/config.toml  # Theme
├── requirements.txt        # Libraries the app needs
└── requirements-dev.txt    # + pytest, for running the tests
```

## 🌐 Data sources (free, no API key)

- **[MFAPI](https://www.mfapi.in)**: full daily NAV history of Indian mutual fund schemes, based on AMFI data. NAVs update once a day after market close.
- **[CoinGecko public API](https://www.coingecko.com/en/api)**: crypto prices. The keyless tier is rate limited (a few calls a minute) and gives about **1 year** of history, so 3Y and CAGR show for funds only. The app caches results and fetches live prices for all coins in a single request to stay within the limit.

---

## 🚀 Run it on your own computer

You need **Python 3.10 or newer**. Check with `python --version` (or `python3 --version` on Mac/Linux).

**1. Open a terminal in the project folder.** Unzip the project, then in VS Code use *File → Open Folder* and *Terminal → New Terminal*.

**2. Create a virtual environment** (a private box for this project's libraries):

```bash
python -m venv .venv
```

**3. Turn it on:**

```bash
# Windows (PowerShell)
.venv\Scripts\Activate.ps1

# Mac / Linux
source .venv/bin/activate
```

You should now see `(.venv)` at the start of the terminal line.

**4. Install the libraries:**

```bash
pip install -r requirements.txt
```

**5. Start the app:**

```bash
streamlit run app.py
```

Your browser opens at `http://localhost:8501`. Press `Ctrl + C` in the terminal to stop it.

**Run the tests (optional):**

```bash
pip install -r requirements-dev.txt
pytest
```

---

## 🐙 Put the code on GitHub

**Option A: in the browser (easiest)**

1. Sign in at [github.com](https://github.com) and click **New repository** (the **+** at the top right).
2. Name it `fund-crypto-tracker`, keep it **Public**, and click **Create repository**.
3. Click **uploading an existing file**, drag in everything from the project folder (not the `.venv` folder), and click **Commit changes**.

**Option B: with Git in the terminal**

```bash
git init
git add .
git commit -m "Fund & Crypto Tracker: first version"
git branch -M main
git remote add origin https://github.com/satvik-holmes/fund-crypto-tracker.git
git push -u origin main
```


## ☁️ Deploy free on Streamlit Community Cloud

1. Go to [share.streamlit.io](https://share.streamlit.io) and sign in with your GitHub account.
2. Click **Create app** → **Deploy a public app from GitHub**.
3. Pick your `fund-crypto-tracker` repository, branch `main`, and main file `app.py`.
4. Optional: under **App URL**, choose a short name like `fund-crypto-tracker-<yourname>`.
5. Click **Deploy**. It takes a couple of minutes the first time.
6. Copy the link (it ends in `.streamlit.app`) and paste it at the top of this README and on your resume.

**If something goes wrong:** open **Manage app** (bottom right of your app) to see the logs. If crypto data shows a rate-limit warning, wait a minute and refresh; the free CoinGecko tier is shared by everyone on the same server. Demo mode always works.

---

## 🧠 How it works (short version)

1. **`api.py`** asks MFAPI and CoinGecko for data and turns the JSON into pandas Series (date → price). If the server says "too many requests" it waits 1s, 2s, 4s and tries again.
2. **`app.py`** wraps those calls in `st.cache_data`, so clicking around the page doesn't re-download anything for a few minutes.
3. **`analytics.py`** does the maths: period returns, CAGR = (end/start)^(1/years) − 1, annualised volatility, max drawdown and big-move detection.
4. **Streamlit** re-runs `app.py` top to bottom on every click and draws the widgets, tables and Plotly charts.

## 🔭 Ideas for next steps

- Email or Telegram alerts for big moves (a scheduled GitHub Action)
- Portfolio mode: enter units held and see total value and gain
- Benchmark each fund against the Nifty 50 (alpha, beta)
- SIP calculator using the real NAV history

---

_For learning only. Not investment advice._
