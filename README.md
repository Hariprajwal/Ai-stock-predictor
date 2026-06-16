# <p align="center"><img src="./assets/rupeeyield_banner.png" alt="RupeeYield Logo" width="800"></p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.9%2B-blue?style=for-the-badge&logo=python&logoColor=white" alt="Python Version">
  <img src="https://img.shields.io/badge/FastAPI-0.100%2B-009688?style=for-the-badge&logo=fastapi&logoColor=white" alt="FastAPI">
  <img src="https://img.shields.io/badge/React-19.0%2B-20232A?style=for-the-badge&logo=react&logoColor=61DAFB" alt="React">
  <img src="https://img.shields.io/badge/Vite-8.0%2B-646CFF?style=for-the-badge&logo=vite&logoColor=white" alt="Vite">
  <img src="https://img.shields.io/badge/SQLite-3-003B57?style=for-the-badge&logo=sqlite&logoColor=white" alt="SQLite">
  <img src="https://img.shields.io/badge/LLM-Consensus_Swarm-E24A62?style=for-the-badge&logo=openai&logoColor=white" alt="LLMs">
</p>

---

## 🌟 Introduction

**RupeeYield** is an autonomous, high-performance market-intelligence platform built to track corporate catalyst events (earnings releases, ex-dividend dates) across the National Stock Exchange of India (NSE). 

Designed for long-term income investors, momentum traders, and fundamental analysts, RupeeYield combines a non-blocking background crawler, a structured SQLite temporal data warehouse, and a key-rotating, multi-provider Large Language Model (LLM) consensus swarm to deliver deep, institutional-grade stock analyses and precise short-term trading forecasts.

---

## 🚀 Key Features

*   **🕵️ Autonomous Background Crawler Daemon**: Continuously scans the entire NSE equity universe (`EQ` series), updating metrics, dividend histories, and upcoming calendar events with rate-limit evasion delays.
*   **📅 Catalyst-Driven Financial Calendar**: Renders standard ex-dividend dates and earnings releases, with an intelligent fallback engine that calculates historical rolling estimations for unscheduled events.
*   **⚖️ Multi-Provider Key-Rotating LLM Swarm (AIBrain)**: Seamlessly failover-scales across 5 major provider APIs (Cerebras, OpenRouter, Google Gemini, Together AI, SambaNova) using dynamic key rotation to bypass rate limits and token exhaustion.
*   **📊 Structured AI Investment Reports**: Synthesizes custom qualitative Markdown reports (Core Business Health, Moats, Upcoming Catalysts, Sentiment Analysis, Risks) and appends a structured JSON trading forecast.
*   **⏱️ SQLite Snapshotting & Analytics**: Automatically records historical price, dividend yield, P/E, and payout metrics to track stock performance trajectories over time.
*   **🎨 Premium Glassmorphic Dashboard**: A fully responsive dark-mode React application powered by Vite, featuring live calendars, interactive stock detail drawers, full watchlist caching, and global search.

---

## 📐 System Architecture

RupeeYield divides duties cleanly between a Python backend daemon and a React Single Page Application (SPA) frontend:

```mermaid
graph TD
    A["NSE CSV Universe & YFinance API"] -->|yfinance Scrape| B["Crawler Engine (crawler.py)"]
    B -->|Temporal Snapshots| C[("SQLite Warehouse (market_data.sqlite)")]
    B -->|Hot Memory Cache| D["JSON Cache (stock_data_cache.json)"]
    
    E["Background Daemon Thread (background_crawler.py)"] -->|Periodic Loop / Wakes 45s| B
    
    F["FastAPI Server (server.py)"] -->|Query Database| C
    F -->|Query Cache| D
    F -->|Trigger Analysis| G["AI Brain API (ai_brain.py)"]
    
    G -->|Rotates 80+ API Keys| H{"Failover Swarm Controller"}
    H -->|Cerebras| I["Cerebras API (gpt-oss-120b)"]
    H -->|OpenRouter| J["OpenRouter (Gemini/Llama/Qwen)"]
    H -->|Google Gemini| K["Gemini API (1.5 Pro/Flash)"]
    H -->|Together/SambaNova| L["Llama 3.3/3.1 Instructs"]
    
    G -->|Caches Report| M["data_cache/analysis/*.json"]
    
    N["React SPA Client (App.jsx)"] -->|REST / CORS| F
```

---

## 📂 Codebase Directory Structure

```filepath
stock results/
├── assets/                     # Media files & visual banners
│   └── rupeeyield_banner.png   # Project dashboard banner
├── data_cache/                 # Active file system caches
│   ├── analysis/               # JSON caches of AI-generated stock reports
│   ├── market_data.sqlite      # Active sqlite database
│   ├── nse_equity_universe.json # Full cached NSE stock metadata list
│   └── stock_data_cache.json   # Watchlist ticker details cache
├── frontend/                   # React SPA Frontend Client
│   ├── dist/                   # Production build directory (Static target)
│   ├── src/                    # React Source Files
│   │   ├── App.css             # Component-specific styles
│   │   ├── App.jsx             # Main interactive Dashboard implementation
│   │   ├── index.css           # Premium Tailwind-inspired custom typography & design system
│   │   ├── main.jsx            # React root mount script
│   │   └── assets/             # Frontend specific SVGs & assets
│   ├── index.html              # HTML5 entry template
│   ├── package.json            # Node.js workspace dependencies & build configurations
│   └── vite.config.js          # Vite build and bundle configuration
├── .env                        # Private API credentials & runtime toggles (Cerebras, Gemini, OpenRouter keys)
├── .gitignore                  # Source control ignores
├── ai_brain.py                 # Key-rotating, multi-LLM analysis & consensus client
├── background_crawler.py       # Threaded background worker loop that runs the scheduler
├── bot_agent.py                # Command-Line utility for manual & autonomous scanning operations
├── config.py                   # Central Python configuration parser (Watchlists, API endpoints)
├── crawler.py                  # Scrapes raw financials & events using yfinance; parses NSE archives
├── market_db.py                # Database connector and migrations layer for SQLite
├── prep_cache.py               # Minimal scratch script to pre-populate JSON caches with initial tickers
└── server.py                   # FastAPI application running endpoints, CORS configuration, & static serving
```

---

## 🗄️ Database Schema & Snapshot Warehouse

The SQLite database (`data_cache/market_data.sqlite`) contains three central tables designed to persist crawls and tracking points:

### 1. `stock_universe`
Tracks the master list of NSE equity assets.
| Column | Type | Description |
| :--- | :--- | :--- |
| `ticker` 🔑 | TEXT | Unique ticker symbol (e.g., `RELIANCE.NS`) |
| `symbol` | TEXT | Stock ticker short code (e.g., `RELIANCE`) |
| `name` | TEXT | Official name of the corporate entity |
| `source` | TEXT | Source registry (e.g., `NSE`) |
| `last_seen_at` | TEXT | Timestamp of registry validation (UTC ISO) |

### 2. `crawl_state`
Coordinates queue priorities for the continuous background crawler.
| Column | Type | Description |
| :--- | :--- | :--- |
| `ticker` 🔑 | TEXT | Unique ticker symbol |
| `last_attempt_at` | TEXT | Timestamp of last crawler run start |
| `last_success_at` | TEXT | Timestamp of last successful crawl |
| `status` | TEXT | Crawler status (`pending`, `running`, `ok`, `error`) |
| `error` | TEXT | Stacktrace summary on exception |
| `attempts` | INTEGER | Consecutive run counters |

### 3. `stock_snapshots`
Captures point-in-time metrics of ticker performance. Useful for charts and history plots.
| Column | Type | Description |
| :--- | :--- | :--- |
| `id` 🔑 | INTEGER | Auto-incrementing identifier |
| `ticker` | TEXT | Unique ticker symbol |
| `captured_at` | TEXT | Precise extraction timestamp |
| `trading_date` | TEXT | Date of metric recording (YYYY-MM-DD) |
| `price` | REAL | Recorded market share price (INR) |
| `dividend_yield` | REAL | Stock annual dividend yield % |
| `payout_ratio` | REAL | Percentage of earnings paid out as dividends |
| `market_cap` | REAL | Market capitalization in INR |
| `pe_ratio` | REAL | Trailing/Forward Price-to-Earnings |
| `event_count` | INTEGER | Active dividend/earnings schedules in calendar |
| `news_count` | INTEGER | Number of news items matched to the stock |
| `payload_json` | TEXT | Full scraped metadata payload stringified |

---

## 🧠 Core Engineering Deep Dives

### 1. Multi-Provider LLM Key Rotation (`ai_brain.py`)
To prevent system downtime during heavy analysis demands, the `AIBrain` maintains a failover sequence across 5 distinct providers. When an API key hits rate limits, returns an HTTP 429, or experiences latency, the brain automatically rotates to the next available API key, eventually falling back to a different model provider:

```text
Request Analysis ──> [Cerebras Key Swarm] (Try Keys 1..N) ──> Failed?
                             │
                             ├──> [OpenRouter API Pool] ──────────> Failed?
                                         │
                                         ├──> [Google Gemini Pro] ─────> Failed?
                                                     │
                                                     └──> [Together/Samba] ──> Failed?
                                                                 │
                                                                 └──> [Local Rule engine]
```

### 2. Historical rolling Dividend Estimations
Not all NSE companies declare dividend ex-dates in advance. To solve this, `server.py` implements a predictive fallback algorithm:
$$\text{Estimated Date} = \text{Current Year} - \text{Current Month} - \text{Average Day of Historic Payments}$$
1. The server gathers historical dividend distributions for the target month over past years.
2. If payments exist for that month in $\ge 1$ previous years, it extracts the payment calendar day (1-31).
3. It averages the payment days, caps the day between $1 \text{ and } 28$, and injects an **Estimated Dividend** event marked with `is_estimate: true`.

---

## ⚙️ Local Installation & Configuration

### Prerequisites
*   **Python**: Version 3.9 or higher.
*   **Node.js**: Version 18.0 or higher.
*   **NPM**: Node package manager.

### Backend Setup
1.  **Clone or Open Workspace**:
    Make sure you are in the project folder containing `server.py`.

2.  **Configure Environment Variables**:
    Create or open the `.env` file in the root directory and configure API keys:
    ```env
    # Host port
    PORT=8000
    
    # Cerebras configuration
    CEREBRAS_API_KEY=your_key_here
    CEREBRAS_API_KEYS=key_1,key_2,key_3
    CEREBRAS_MODEL=gpt-oss-120b
    
    # Optional failovers
    GOOGLE_AI_API_KEYS=gemini_key_1,gemini_key_2
    OPENROUTER_API_KEYS=openrouter_key_1,openrouter_key_2
    TOGETHER_API_KEYS=together_key_1,together_key_2
    SAMBANOVA_API_KEYS=sambanova_key_1
    ```

3.  **Install Python Dependencies**:
    ```bash
    pip install fastapi uvicorn yfinance requests python-dotenv pydantic sqlite3
    ```

4.  **Initialize Cache**:
    Pre-populate the local cache with top tickers (RELIANCE, TCS, ITC, COALINDIA) to enable instant startup:
    ```bash
    python prep_cache.py
    ```

5.  **Run FastAPI Web Server**:
    ```bash
    python server.py
    ```
    The API will start at `http://localhost:8000`.

### Frontend Setup
1.  **Navigate to the Frontend Directory**:
    ```bash
    cd frontend
    ```
2.  **Install Dependencies**:
    ```bash
    npm install
    ```
3.  **Run the Frontend Dev Server**:
    ```bash
    npm run dev
    ```
    The application will be accessible at `http://localhost:5173`.
4.  **Production Build** (Optional - if serving directly from FastAPI root):
    ```bash
    npm run build
    ```
    Vite compiles output to `frontend/dist/`. FastAPI serves these files dynamically on visiting `http://localhost:8000/`.

---

## 🖥️ Command-Line Usage

The `bot_agent.py` script lets you run crawls or force pre-caching from the CLI:

```bash
# Run crawler test mode (runs for 5 priority stocks, outputs metrics, and exits)
python bot_agent.py --test-mode

# Run crawler for up to 100 stocks
python bot_agent.py --limit 100

# Scan-Only Mode (Refreshes stock details without making API calls for AI analysis)
python bot_agent.py --scan-only

# Continuous Daemon Mode (Runs forever, crawls stock list, sleeps 30 minutes, repeats)
python bot_agent.py --continuous
```

---

## 🔌 API Reference Endpoints

All responses are served in JSON format:

| Endpoint | Method | Query Parameters | Description |
| :--- | :--- | :--- | :--- |
| `/api/stocks` | `GET` | `q` (filter), `limit` (max returns), `include_universe` (bool) | Fetches current cached watchlists plus NSE universe stocks. |
| `/api/search` | `POST` | Body: `{"ticker": "TCS"}` | Resolves, crawls, stores in DB, and returns stock metrics. |
| `/api/calendar` | `GET` | `month` (integer), `year` (integer) | Returns active events and predictions for the selected month. |
| `/api/news` | `GET` | - | Pulls Yahoo Finance RSS feed and flags tickers in the watchlist. |
| `/api/analyze` | `GET` | `ticker` (string) | Returns cached AI reports or triggers a rotating API crawl to generate a new one. |
| `/api/crawl/status` | `GET` | - | Returns database crawler metrics (totals, counts, status of last run). |
| `/api/stocks/{ticker}/history` | `GET` | `limit` (integer) | Fetches snapshot logs for trend tracking. |

### Sample AI Analysis Response (`/api/analyze?ticker=RELIANCE.NS`)
```json
{
  "ticker": "RELIANCE.NS",
  "name": "Reliance Industries Limited",
  "analysis_md": "# Investment Analysis: Reliance Industries\n\n### Overview & Business Health\nReliance Industries Limited (RIL) is India's largest conglomerate...",
  "forecast_data": {
    "buy_rating": 85,
    "buy_before": "2026-06-25",
    "buy_after": "2026-07-02",
    "ideal_buy_price": 2850.00,
    "target_price": 3150.00,
    "stop_loss": 2700.00,
    "expected_profit_pct": 10.5,
    "time_horizon": "2-4 weeks",
    "confidence": 80,
    "catalyst": "earnings release",
    "forecast": "Strong retail growth and tariff hikes in telecom expected to drive robust short-term earnings gains."
  },
  "provider": "cerebras",
  "model": "gpt-oss-120b",
  "source_dividend_yield": 0.35,
  "source_price": 2912.45,
  "created_at": "2026-06-16 22:50:00"
}
```

---

## 🗺️ Future Roadmap

- [ ] **Multi-Agent Debates**: Implement multi-model consensus where multiple LLM models debate the bullish and bearish cases before outputting a consensus score.
- [ ] **Real-Time Webhooks**: Integrate push notifications (SMS/Telegram) for subscribers when an AI buy recommendation is updated or an ex-dividend date is announced.
- [ ] **Technical Indicators Layer**: Combine MACD, RSI, and exponential moving averages (EMA) with LLM fundamental logic for a unified quant-mental rating.
- [ ] **Portfolio Tracking Integration**: Allow users to securely input their holdings and calculate rolling future dividend yields based on actual purchase costs.

---

## 💳 Credits & License

*   **Project Lead**: Built by **Hari Prajwal**
*   **License**: MIT License
