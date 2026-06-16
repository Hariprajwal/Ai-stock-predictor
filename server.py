import os
import json
import datetime
import urllib.request
import xml.etree.ElementTree as ET
import requests
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from ai_brain import AIBrain
from background_crawler import crawler_runtime_status, start_background_crawler, stop_background_crawler
from market_db import get_stock_history, init_market_db, record_cached_stock_snapshots, upsert_universe

import config
from crawler import (
    load_cached_stock_data, 
    crawl_and_cache_ticker, 
    resolve_ticker, 
    format_indian_currency,
    get_nse_equity_universe
)

app = FastAPI(title="RupeeYield - Indian Stock Calendar API by Hari Prajwal")

# Enable CORS for frontend development
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Initialize cache on startup
@app.on_event("startup")
async def startup_event():
    print("Starting server, pre-loading stock cache...")
    try:
        init_market_db()
        upsert_universe(get_nse_equity_universe())
        # Load cache, will crawl default watchlists if empty/stale
        cache = load_cached_stock_data()
        record_cached_stock_snapshots(cache.get("stocks", {}))
        start_background_crawler()
    except Exception as e:
        print(f"Error initializing cache on startup: {e}")

@app.on_event("shutdown")
async def shutdown_event():
    stop_background_crawler()

class SearchRequest(BaseModel):
    ticker: str

def stock_summary_from_details(ticker, stock):
    return {
        "ticker": ticker,
        "symbol": ticker.replace(".NS", ""),
        "name": stock.get("name"),
        "sector": stock.get("sector"),
        "industry": stock.get("industry"),
        "price": stock.get("price"),
        "formatted_price": stock.get("formatted_price"),
        "dividend_yield": stock.get("dividend_yield"),
        "payout_ratio": stock.get("payout_ratio"),
        "market_cap": stock.get("market_cap"),
        "formatted_market_cap": stock.get("formatted_market_cap"),
        "pe_ratio": stock.get("pe_ratio"),
        "last_updated": stock.get("last_updated"),
        "is_cached": True
    }

@app.get("/api/stocks")
def get_stocks(
    q: str = Query(default=""),
    limit: int = Query(default=200, ge=1, le=1500),
    include_universe: bool = Query(default=True)
):
    """
    Returns cached stock details plus the NSE equity universe for market-wide search.
    Cached rows include live metrics; uncached universe rows can be crawled on demand.
    """
    cache = load_cached_stock_data()
    cached_stocks = [
        stock_summary_from_details(ticker, stock)
        for ticker, stock in cache.get("stocks", {}).items()
    ]

    universe_rows = []
    if include_universe:
        cached_tickers = {stock["ticker"] for stock in cached_stocks}
        for row in get_nse_equity_universe():
            if row["ticker"] in cached_tickers:
                continue
            universe_rows.append({
                **row,
                "sector": "Not crawled yet",
                "industry": "Not crawled yet",
                "price": None,
                "formatted_price": "Crawl to load",
                "dividend_yield": 0.0,
                "is_cached": False
            })

    stocks = cached_stocks + universe_rows
    query = q.strip().lower()
    if query:
        stocks = [
            stock for stock in stocks
            if query in stock.get("ticker", "").lower()
            or query in stock.get("symbol", "").lower()
            or query in stock.get("name", "").lower()
            or query in stock.get("sector", "").lower()
        ]

    stocks.sort(key=lambda stock: (not stock.get("is_cached"), stock.get("symbol", "")))
    return {
        "count": len(stocks),
        "stocks": stocks[:limit],
        "cached_count": len(cached_stocks),
        "universe_count": len(cached_stocks) + len(universe_rows)
    }

@app.get("/api/crawl/status")
def get_background_crawl_status():
    return crawler_runtime_status()

@app.get("/api/stocks/{ticker}/history")
def get_stock_snapshot_history(
    ticker: str,
    limit: int = Query(default=30, ge=1, le=200)
):
    resolved = resolve_ticker(ticker) or ticker.upper()
    return {
        "ticker": resolved,
        "history": get_stock_history(resolved, limit=limit)
    }

@app.get("/api/calendar")
def get_calendar(
    month: int = Query(default=None),
    year: int = Query(default=None)
):
    """
    Returns calendar events for a specific month and year.
    Defaults to the current month and year.
    """
    now = datetime.datetime.now()
    if not month:
        month = now.month
    if not year:
        year = now.year
        
    cache = load_cached_stock_data()
    stocks = cache.get("stocks", {})
    
    calendar_events = []
    month_str = f"{year}-{month:02d}"
    
    for ticker, stock in stocks.items():
        ticker_short = ticker.replace(".NS", "")
        # 1. Parse official scheduled events
        for event in stock.get("events", []):
            event_date = event.get("date", "")
            if event_date.startswith(month_str):
                calendar_events.append({
                    "ticker": ticker,
                    "ticker_short": ticker_short,
                    "name": stock.get("name"),
                    "sector": stock.get("sector"),
                    "price": stock.get("price"),
                    "formatted_price": stock.get("formatted_price"),
                    "dividend_yield": stock.get("dividend_yield"),
                    "date": event_date,
                    "type": event.get("type"), # 'dividend' or 'earnings'
                    "title": event.get("title"),
                    "detail": event.get("detail"),
                    "is_estimate": False
                })
                
        # 2. Estimate upcoming dividends based on history if no official ex-date is scheduled
        # for this month.
        has_official_dividend_this_month = any(
            e.get("date", "").startswith(month_str) and e.get("type") == "dividend"
            for e in stock.get("events", [])
        )
        
        if not has_official_dividend_this_month:
            history = stock.get("dividends_history", [])
            past_month_payments = []
            
            # Find payments in this calendar month in past years
            for div in history:
                div_date = div.get("date", "") # YYYY-MM-DD
                try:
                    dt = datetime.datetime.strptime(div_date, "%Y-%m-%d")
                    if dt.month == month and dt.year < year:
                        past_month_payments.append({
                            "day": dt.day,
                            "amount": div.get("amount", 0.0)
                        })
                except Exception:
                    continue
                    
            # If they paid in this month in at least 2 past years, generate an estimate
            if len(past_month_payments) >= 1:
                avg_day = int(sum(p["day"] for p in past_month_payments) / len(past_month_payments))
                avg_amount = sum(p["amount"] for p in past_month_payments) / len(past_month_payments)
                
                # Cap the day at valid calendar days
                avg_day = min(max(avg_day, 1), 28)
                estimated_date = f"{year}-{month:02d}-{avg_day:02d}"
                
                calendar_events.append({
                    "ticker": ticker,
                    "ticker_short": ticker_short,
                    "name": stock.get("name"),
                    "sector": stock.get("sector"),
                    "price": stock.get("price"),
                    "formatted_price": stock.get("formatted_price"),
                    "dividend_yield": stock.get("dividend_yield"),
                    "date": estimated_date,
                    "type": "dividend_estimate",
                    "title": "Estimated Dividend",
                    "detail": f"{stock.get('name')} historically pays a dividend around this time. (Est: {format_indian_currency(avg_amount, stock.get('currency'))})",
                    "is_estimate": True
                })
                
    # Sort events by date
    calendar_events.sort(key=lambda x: x["date"])
    return {
        "year": year,
        "month": month,
        "events": calendar_events
    }

@app.get("/api/news")
def get_market_news():
    """
    Fetches and parses top stock market news from Yahoo Finance RSS.
    Injects matching tickers from our watchlist.
    """
    url = "https://finance.yahoo.com/news/rssindex"
    req = urllib.request.Request(
        url, 
        headers={'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'}
    )
    
    news_items = []
    
    try:
        with urllib.request.urlopen(req) as response:
            xml_data = response.read()
            root = ET.fromstring(xml_data)
            items = root.findall(".//channel/item")
            
            cache = load_cached_stock_data()
            stocks = cache.get("stocks", {})
            
            for item in items[:15]:
                title_el = item.find("title")
                link_el = item.find("link")
                pubDate_el = item.find("pubDate")
                desc_el = item.find("description")
                
                title = title_el.text if title_el is not None else "No Title"
                link = link_el.text if link_el is not None else "No Link"
                pub_date = pubDate_el.text if pubDate_el is not None else "No Date"
                description = desc_el.text if desc_el is not None else ""
                
                # Check if any tickers are mentioned in title or description
                mentioned_tickers = []
                for ticker, stock in stocks.items():
                    name_parts = stock.get("name", "").split()
                    short_name = name_parts[0] if name_parts else ""
                    ticker_short = ticker.replace(".NS", "")
                    
                    if (ticker_short.lower() in title.lower() or 
                        (short_name and len(short_name) > 3 and short_name.lower() in title.lower())):
                        mentioned_tickers.append({
                            "ticker": ticker,
                            "name": stock.get("name")
                        })
                        
                news_items.append({
                    "title": title,
                    "link": link,
                    "pub_date": pub_date,
                    "description": description,
                    "tickers": mentioned_tickers
                })
    except Exception as e:
        print(f"Error fetching Yahoo RSS News: {e}")
        # Return empty list or fallback
        
    return news_items

@app.post("/api/search")
def search_ticker(request: SearchRequest):
    """
    Resolves ticker, crawls yfinance, caches details, and returns stock info.
    """
    ticker_clean = request.ticker.strip().upper()
    if not ticker_clean:
        raise HTTPException(status_code=400, detail="Ticker cannot be empty")
        
    resolved = resolve_ticker(ticker_clean)
    if not resolved:
        # Try raw ticker in case it's a global ticker or fallback
        resolved = ticker_clean
        
    stock_details = crawl_and_cache_ticker(resolved)
    if not stock_details:
        raise HTTPException(status_code=404, detail=f"Ticker '{ticker_clean}' could not be crawled or resolved.")
        
    return stock_details

@app.get("/api/analyze")
def analyze_stock(ticker: str = Query(...)):
    """
    Generates a deep AI analysis for a ticker using the key-rotating AI Brain.
    Caches the analysis to prevent duplicate API costs.
    """
    resolved = resolve_ticker(ticker) or ticker
    cache = load_cached_stock_data()
    stocks = cache.get("stocks", {})
    
    # If the ticker is not in cache, crawl it first
    if resolved not in stocks:
        stock_details = crawl_and_cache_ticker(resolved)
        if not stock_details:
            raise HTTPException(status_code=404, detail=f"Ticker '{ticker}' not found or crawlable")
    else:
        stock_details = stocks[resolved]
        
    # Check if analysis is already cached and fresh (3 days)
    analysis_cache_file = os.path.join(config.CACHE_DIR, "analysis", f"{resolved}.json")
    if os.path.exists(analysis_cache_file):
        try:
            with open(analysis_cache_file, "r") as f:
                cached_analysis = json.load(f)
            last_upd_str = cached_analysis.get("created_at")
            required_forecast_fields = {
                "ideal_buy_price",
                "target_price",
                "stop_loss",
                "time_horizon",
                "confidence"
            }
            cached_forecast = cached_analysis.get("forecast_data") or {}
            source_yield_matches = (
                "source_dividend_yield" in cached_analysis
                and abs(float(cached_analysis.get("source_dividend_yield") or 0) - float(stock_details.get("dividend_yield") or 0)) < 0.01
            )
            if last_upd_str and source_yield_matches and required_forecast_fields.issubset(cached_forecast.keys()):
                last_upd = datetime.datetime.strptime(last_upd_str, "%Y-%m-%d %H:%M:%S")
                if datetime.datetime.now() - last_upd < datetime.timedelta(days=3):
                    print(f"Returning cached AI analysis for {resolved}...")
                    return cached_analysis
        except Exception as e:
            print(f"Error loading analysis cache: {e}")
            
    # Call AIBrain to perform key-rotating AI analysis
    print(f"Generating key-rotating AI analysis for {resolved}...")
    try:
        analysis_data = AIBrain.analyze_stock(stock_details)
        
        # Save to cache
        with open(analysis_cache_file, "w") as f:
            json.dump(analysis_data, f, indent=2)
            
        return analysis_data
    except Exception as e:
        print(f"AI Brain completely failed: {e}")
        # Local fallback
        fallback_data = AIBrain._generate_fallback_analysis(stock_details)
        return fallback_data

# Mount React frontend static files (if they exist)
frontend_dist_path = os.path.join(os.path.dirname(__file__), "frontend", "dist")
if os.path.exists(frontend_dist_path):
    app.mount("/", StaticFiles(directory=frontend_dist_path, html=True), name="static")
    
    # Catch-all route for React SPA routing
    @app.exception_handler(404)
    async def custom_404_handler(request, exc):
        return FileResponse(os.path.join(frontend_dist_path, "index.html"))
else:
    @app.get("/")
    def index():
        return {"message": "Welcome to the Indian Stock Calendar API! Built by Hari Prajwal. Build/dist folder not found yet."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=config.PORT, reload=True)
