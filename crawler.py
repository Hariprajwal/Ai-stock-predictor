import os
import json
import datetime
import csv
import urllib.request
from threading import RLock
import yfinance as yf
from config import CACHE_DIR, DEFAULT_INDIAN_TICKERS
from market_db import record_stock_snapshot

CACHE_FILE = os.path.join(CACHE_DIR, "stock_data_cache.json")
UNIVERSE_CACHE_FILE = os.path.join(CACHE_DIR, "nse_equity_universe.json")
NSE_EQUITIES_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"
CACHE_LOCK = RLock()

def format_indian_currency(amount, currency="INR"):
    if amount is None:
        return "N/A"
    
    symbol = "₹" if currency == "INR" else "$"
    
    if currency != "INR":
        if amount >= 1e9:
            return f"{symbol}{amount / 1e9:.2f}B"
        elif amount >= 1e6:
            return f"{symbol}{amount / 1e6:.2f}M"
        else:
            return f"{symbol}{amount:,.2f}"
            
    # For Indian Rupees, format as Lakhs / Crores
    if amount >= 10000000:  # 1 Crore
        return f"₹{amount / 10000000:.2f} Cr"
    elif amount >= 100000:  # 1 Lakh
        return f"₹{amount / 100000:.2f} L"
    else:
        return f"₹{amount:,.2f}"

def normalize_percent(value):
    if value is None:
        return 0.0
    try:
        numeric = float(value)
    except (TypeError, ValueError):
        return 0.0
    return numeric if numeric > 1 else numeric * 100

def normalize_cached_stock(stock):
    if not isinstance(stock, dict):
        return stock
    dividend_yield = stock.get("dividend_yield")
    if isinstance(dividend_yield, (int, float)) and dividend_yield > 25:
        stock["dividend_yield"] = round(dividend_yield / 100, 4)
    return stock

def resolve_ticker(ticker_symbol):
    """
    Cleans and resolves the stock ticker.
    If the user searches RELIANCE, we append .NS for Indian market.
    If they search RELIANCE.NS or AAPL, we keep it as is.
    """
    ticker_clean = ticker_symbol.strip().upper()
    if not ticker_clean:
        return None
        
    # If no dot is present, check if appending .NS yields a valid stock
    if "." not in ticker_clean:
        try:
            t_ns = yf.Ticker(f"{ticker_clean}.NS")
            # Try to fetch history or info briefly to see if it exists
            info = t_ns.info
            if info and info.get("longName"):
                return f"{ticker_clean}.NS"
        except Exception:
            pass
            
    return ticker_clean

def get_nse_equity_universe(force_refresh=False):
    """
    Returns the official NSE EQ-series stock universe.
    The list is cached separately so the app can expose market-wide search
    without crawling every ticker during normal server startup.
    """
    if os.path.exists(UNIVERSE_CACHE_FILE) and not force_refresh:
        try:
            with open(UNIVERSE_CACHE_FILE, "r") as f:
                cached = json.load(f)
            last_updated = datetime.datetime.strptime(cached.get("last_updated", ""), "%Y-%m-%d %H:%M:%S")
            if datetime.datetime.now() - last_updated < datetime.timedelta(days=7):
                return cached.get("stocks", [])
        except Exception as e:
            print(f"Error loading NSE universe cache: {e}")

    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36"
    }
    req = urllib.request.Request(NSE_EQUITIES_URL, headers=headers)

    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            csv_data = response.read().decode("utf-8")

        stocks = []
        reader = csv.DictReader(csv_data.splitlines())
        for row in reader:
            clean_row = {key.strip(): value for key, value in row.items() if key}
            if clean_row.get("SERIES", "").strip().upper() != "EQ":
                continue
            symbol = clean_row.get("SYMBOL", "").strip().upper()
            name = clean_row.get("NAME OF COMPANY", "").strip()
            if symbol:
                stocks.append({
                    "ticker": f"{symbol}.NS",
                    "symbol": symbol,
                    "name": name or symbol,
                    "source": "NSE"
                })

        stocks.sort(key=lambda item: item["symbol"])
        with open(UNIVERSE_CACHE_FILE, "w") as f:
            json.dump({
                "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                "stocks": stocks
            }, f, indent=2)
        return stocks
    except Exception as e:
        print(f"Failed to download NSE universe: {e}")
        return [
            {
                "ticker": ticker,
                "symbol": ticker.replace(".NS", ""),
                "name": ticker.replace(".NS", ""),
                "source": "fallback"
            }
            for ticker in DEFAULT_INDIAN_TICKERS
        ]

def crawl_stock_details(ticker_symbol):
    """
    Crawls Yahoo Finance using yfinance for a single stock ticker.
    Extracts info, upcoming dividends/earnings, and recent news.
    """
    print(f"Crawling details for {ticker_symbol}...")
    try:
        ticker = yf.Ticker(ticker_symbol)
        info = ticker.info
        
        long_name = info.get("longName", ticker_symbol)
        sector = info.get("sector", "N/A")
        industry = info.get("industry", "N/A")
        currency = info.get("currency", "INR")
        
        # Financial stats
        price = info.get("currentPrice") or info.get("previousClose") or 0.0
        dividend_yield = info.get("dividendYield")
        payout_ratio = info.get("payoutRatio")
        market_cap = info.get("marketCap")
        pe_ratio = info.get("trailingPE") or info.get("forwardPE")
        fifty_two_week_high = info.get("fiftyTwoWeekHigh")
        fifty_two_week_low = info.get("fiftyTwoWeekLow")
        
        # Dividends history (last 5)
        div_history = []
        try:
            divs = ticker.dividends
            if not divs.empty:
                # Get last 5 dividends
                last_divs = divs.tail(5)
                for date, amount in last_divs.items():
                    div_history.append({
                        "date": date.strftime("%Y-%m-%d") if hasattr(date, "strftime") else str(date)[:10],
                        "amount": float(amount)
                    })
                # Sort descending
                div_history.reverse()
        except Exception as e:
            print(f"Error fetching dividend history for {ticker_symbol}: {e}")
            
        # Upcoming Events Calendar
        events = []
        try:
            calendar = ticker.calendar
            if calendar:
                # Ex-Dividend Date
                ex_div_date = calendar.get("Ex-Dividend Date")
                if ex_div_date:
                    # Could be datetime.date or list/string
                    date_str = ex_div_date.strftime("%Y-%m-%d") if hasattr(ex_div_date, "strftime") else str(ex_div_date)[:10]
                    
                    # Estimate dividend amount from info
                    last_dividend_value = info.get("lastDividendValue")
                    dividend_rate = info.get("dividendRate")
                    
                    div_val_str = ""
                    if last_dividend_value:
                        div_val_str = f" (Est: {format_indian_currency(last_dividend_value, currency)})"
                    elif dividend_rate:
                        div_val_str = f" (Est Rate: {format_indian_currency(dividend_rate, currency)})"
                        
                    events.append({
                        "date": date_str,
                        "type": "dividend",
                        "title": "Dividend Ex-Date",
                        "detail": f"{long_name} goes ex-dividend{div_val_str}."
                    })
                
                # Earnings Date
                earnings_date = calendar.get("Earnings Date")
                if earnings_date:
                    if isinstance(earnings_date, list) and len(earnings_date) > 0:
                        earning_dt = earnings_date[0]
                    else:
                        earning_dt = earnings_date
                        
                    date_str = earning_dt.strftime("%Y-%m-%d") if hasattr(earning_dt, "strftime") else str(earning_dt)[:10]
                    
                    eps_avg = calendar.get("Earnings Average")
                    eps_str = f" (Est EPS: {eps_avg:.2f})" if eps_avg is not None else ""
                    
                    events.append({
                        "date": date_str,
                        "type": "earnings",
                        "title": "Earnings Announcement",
                        "detail": f"{long_name} scheduled to report earnings{eps_str}."
                    })
        except Exception as e:
            print(f"Error parsing calendar for {ticker_symbol}: {e}")
            
        # Fallback to dividend history if upcoming dividend is not in calendar
        # but was recently announced or if we want to infer standard frequency
        # For Indian stocks, they usually pay 1-4 times a year
        
        # Recent News
        news_items = []
        try:
            raw_news = ticker.news
            if raw_news:
                for item in raw_news[:5]:
                    content = item.get("content", {})
                    if content:
                        title = content.get("title")
                        summary = content.get("summary") or content.get("description", "")
                        pub_date = content.get("pubDate", "")
                        provider = content.get("provider", {}).get("displayName", "Yahoo Finance")
                        url = content.get("canonicalUrl", {}).get("url") or content.get("clickThroughUrl", {}).get("url")
                        
                        if title and url:
                            news_items.append({
                                "title": title,
                                "summary": summary,
                                "pub_date": pub_date,
                                "provider": provider,
                                "url": url
                            })
        except Exception as e:
            print(f"Error fetching news for {ticker_symbol}: {e}")
            
        stock_data = {
            "ticker": ticker_symbol,
            "name": long_name,
            "sector": sector,
            "industry": industry,
            "currency": currency,
            "price": float(price) if price else 0.0,
            "formatted_price": format_indian_currency(price, currency),
            "dividend_yield": normalize_percent(dividend_yield),
            "payout_ratio": normalize_percent(payout_ratio),
            "market_cap": market_cap,
            "formatted_market_cap": format_indian_currency(market_cap, currency),
            "pe_ratio": float(pe_ratio) if pe_ratio else None,
            "fifty_two_high": float(fifty_two_week_high) if fifty_two_week_high else None,
            "fifty_two_low": float(fifty_two_week_low) if fifty_two_week_low else None,
            "formatted_fifty_two_high": format_indian_currency(fifty_two_week_high, currency) if fifty_two_week_high else "N/A",
            "formatted_fifty_two_low": format_indian_currency(fifty_two_week_low, currency) if fifty_two_week_low else "N/A",
            "dividends_history": div_history,
            "events": events,
            "news": news_items,
            "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        return stock_data
    except Exception as e:
        print(f"Failed to crawl {ticker_symbol}: {e}")
        return None

def load_cached_stock_data(force_refresh=False):
    """
    Loads stock data cache. If cache does not exist, or force_refresh is True,
    crawls the default watchlist.
    """
    cache_exists = os.path.exists(CACHE_FILE)
    
    if cache_exists and not force_refresh:
        try:
            with CACHE_LOCK:
                with open(CACHE_FILE, "r") as f:
                    data = json.load(f)
                
            # Verify if the cache is stale (older than 24 hours)
            if "last_updated" in data:
                for stock in data.get("stocks", {}).values():
                    normalize_cached_stock(stock)
                last_upd = datetime.datetime.strptime(data["last_updated"], "%Y-%m-%d %H:%M:%S")
                if datetime.datetime.now() - last_upd < datetime.timedelta(hours=24):
                    print("Loading stock data from local cache...")
                    return data
            print("Cache is older than 24 hours. Refreshing...")
        except Exception as e:
            print(f"Error loading cache: {e}. Re-crawling...")
            
    # Re-crawl default watchlist
    refreshed_data = {
        "stocks": {},
        "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    }
    
    # In order to not block the server start for too long, we will fetch data
    # sequentially. (For 22 tickers it takes around 30 seconds).
    # We will write what we crawl so we don't lose progress if it gets interrupted.
    for ticker in DEFAULT_INDIAN_TICKERS:
        stock_details = crawl_stock_details(ticker)
        if stock_details:
            refreshed_data["stocks"][ticker] = stock_details
            
    # Save cache
    save_stock_data_cache(refreshed_data)
    return refreshed_data

def save_stock_data_cache(data):
    """Saves stock data to the cache JSON file."""
    try:
        with CACHE_LOCK:
            with open(CACHE_FILE, "w") as f:
                json.dump(data, f, indent=2)
        print("Stock cache saved successfully.")
    except Exception as e:
        print(f"Failed to save stock cache: {e}")

def crawl_and_cache_ticker(ticker_symbol):
    """
    Crawls a single ticker, adds it to the cached file, and returns its details.
    """
    ticker_resolved = resolve_ticker(ticker_symbol)
    if not ticker_resolved:
        return None
        
    # Check if already in cache and not stale
    cache = load_cached_stock_data()
    if ticker_resolved in cache.get("stocks", {}):
        stock = cache["stocks"][ticker_resolved]
        last_upd_str = stock.get("last_updated")
        if last_upd_str:
            last_upd = datetime.datetime.strptime(last_upd_str, "%Y-%m-%d %H:%M:%S")
            if datetime.datetime.now() - last_upd < datetime.timedelta(hours=12):
                print(f"Ticker {ticker_resolved} already in cache and fresh.")
                return stock
                
    # Crawl fresh details
    details = crawl_stock_details(ticker_resolved)
    if details:
        record_stock_snapshot(details)
        cache["stocks"][ticker_resolved] = details
        # Update timestamp of the cache itself
        cache["last_updated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        save_stock_data_cache(cache)
        return details
    return None
