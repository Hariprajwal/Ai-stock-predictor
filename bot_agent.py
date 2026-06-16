import os
import csv
import json
import time
import urllib.request
import argparse
import datetime
import random
from config import CACHE_DIR, DEFAULT_INDIAN_TICKERS
from crawler import crawl_stock_details, CACHE_FILE, save_stock_data_cache
from ai_brain import AIBrain

# Creator Credit
__creator__ = "Hari Prajwal"

NSE_EQUITIES_URL = "https://archives.nseindia.com/content/equities/EQUITY_L.csv"

def get_nse_equities_list():
    """
    Downloads and parses the official NSE equity list.
    Returns list of dictionaries containing SYMBOL and NAME OF COMPANY.
    """
    print(f"[{__creator__} Stock Bot] Fetching official NSE equities list from: {NSE_EQUITIES_URL}...")
    headers = {
        'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
    }
    
    req = urllib.request.Request(NSE_EQUITIES_URL, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=15) as response:
            csv_data = response.read().decode('utf-8')
            
        reader = csv.DictReader(csv_data.splitlines())
        equities = []
        for row in reader:
            clean_row = {key.strip(): value for key, value in row.items() if key}
            # Series 'EQ' represents standard equity shares
            if clean_row.get("SERIES", "").strip().upper() == "EQ":
                equities.append({
                    "symbol": clean_row.get("SYMBOL", "").strip().upper() + ".NS",
                    "name": clean_row.get("NAME OF COMPANY", "").strip()
                })
        print(f"[{__creator__} Stock Bot] Successfully loaded {len(equities)} equities from NSE.")
        return equities
    except Exception as e:
        print(f"[{__creator__} Stock Bot] Failed to fetch NSE equities list: {e}")
        # Return default tickers as fallback
        return [{"symbol": t, "name": t.replace(".NS", "")} for t in DEFAULT_INDIAN_TICKERS]

def load_local_cache():
    if os.path.exists(CACHE_FILE):
        try:
            with open(CACHE_FILE, "r") as f:
                return json.load(f)
        except Exception as e:
            print(f"[{__creator__} Stock Bot] Error reading cache file: {e}")
    return {"stocks": {}, "last_updated": ""}

def save_cache_atomically(data):
    temp_file = CACHE_FILE + ".tmp"
    try:
        # Save cache to temp file
        with open(temp_file, "w") as f:
            json.dump(data, f, indent=2)
        # Rename temp file to actual cache file
        if os.path.exists(CACHE_FILE):
            os.remove(CACHE_FILE)
        os.rename(temp_file, CACHE_FILE)
        print(f"[{__creator__} Stock Bot] Stock cache updated atomically.")
    except Exception as e:
        print(f"[{__creator__} Stock Bot] Failed to save cache atomically: {e}")
        if os.path.exists(temp_file):
            try:
                os.remove(temp_file)
            except Exception:
                pass

def check_upcoming_catalysts(stock_data):
    """
    Checks if there are any events (dividends or earnings) in the next 30 days.
    """
    events = stock_data.get("events", [])
    if not events:
        return False
        
    today = datetime.date.today()
    target_window = today + datetime.timedelta(days=30)
    
    for event in events:
        date_str = event.get("date")
        if date_str:
            try:
                event_date = datetime.datetime.strptime(date_str, "%Y-%m-%d").date()
                if today <= event_date <= target_window:
                    return True
            except Exception:
                continue
    return False

def run_agent(limit=1000, test_mode=False, scan_only=False, continuous=False):
    print(f"============================================================")
    print(f"[{__creator__} Stock Bot] Starting Autonomous Background Crawler...")
    print(f"Created by: {__creator__}")
    print(f"Settings: Limit={limit}, Test Mode={test_mode}, Scan Only={scan_only}, Continuous={continuous}")
    print(f"============================================================")
    
    # Create required analysis folder in cache
    os.makedirs(os.path.join(CACHE_DIR, "analysis"), exist_ok=True)
    
    while True:
        # Load the overall NSE equities list
        all_equities = get_nse_equities_list()
        
        # Prioritize DEFAULT_INDIAN_TICKERS so they are always scanned first
        priority_symbols = [t for t in DEFAULT_INDIAN_TICKERS]
        
        prioritized_list = []
        # Add priority items
        for eq in all_equities:
            if eq["symbol"] in priority_symbols:
                prioritized_list.append(eq)
                
        # Add the remaining items
        for eq in all_equities:
            if eq["symbol"] not in priority_symbols:
                prioritized_list.append(eq)
                
        # Handle limit
        if test_mode:
            scan_list = prioritized_list[:5]
        else:
            scan_list = prioritized_list[:limit]
            
        print(f"[{__creator__} Stock Bot] Planning to scan {len(scan_list)} equities in this pass.")
        
        # Load existing cache to check if we can skip fresh crawls
        cache_data = load_local_cache()
        if "stocks" not in cache_data:
            cache_data["stocks"] = {}
            
        crawled_count = 0
        ai_analyzed_count = 0
        
        for idx, item in enumerate(scan_list):
            ticker = item["symbol"]
            print(f"[{__creator__} Stock Bot] [{idx + 1}/{len(scan_list)}] Inspecting {ticker}...")
            
            # Check cache freshness
            already_cached = ticker in cache_data["stocks"]
            fresh = False
            if already_cached:
                last_updated_str = cache_data["stocks"][ticker].get("last_updated")
                if last_updated_str:
                    try:
                        last_upd = datetime.datetime.strptime(last_updated_str, "%Y-%m-%d %H:%M:%S")
                        # If updated within the last 12 hours, consider it fresh
                        if datetime.datetime.now() - last_upd < datetime.timedelta(hours=12):
                            fresh = True
                    except Exception:
                        pass
                        
            stock_details = None
            if already_cached and fresh:
                print(f"[{__creator__} Stock Bot] Ticker {ticker} is fresh in cache. Skipping yfinance crawl.")
                stock_details = cache_data["stocks"][ticker]
            else:
                # Need to crawl details
                print(f"[{__creator__} Stock Bot] Crawling {ticker} from Yahoo Finance...")
                stock_details = crawl_stock_details(ticker)
                # Sleep to avoid rate limits
                time.sleep(1.5)
                
                if stock_details:
                    cache_data["stocks"][ticker] = stock_details
                    cache_data["last_updated"] = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                    # Save atomically
                    save_cache_atomically(cache_data)
                    crawled_count += 1
                else:
                    print(f"[{__creator__} Stock Bot] Warning: Crawl failed for {ticker}")
                    # Keep previous details if available
                    if already_cached:
                        stock_details = cache_data["stocks"][ticker]
            
            # Decide if we need to pre-cache the AI analysis
            if stock_details and not scan_only:
                # Check if upcoming events exist in 30 days
                has_catalyst = check_upcoming_catalysts(stock_details)
                
                # Check if analysis is already cached and fresh (3 days)
                analysis_file = os.path.join(CACHE_DIR, "analysis", f"{ticker}.json")
                analysis_exists = os.path.exists(analysis_file)
                analysis_fresh = False
                
                if analysis_exists:
                    try:
                        with open(analysis_file, "r") as f:
                            a_data = json.load(f)
                        created_at_str = a_data.get("created_at")
                        if created_at_str:
                            created_at = datetime.datetime.strptime(created_at_str, "%Y-%m-%d %H:%M:%S")
                            if datetime.datetime.now() - created_at < datetime.timedelta(days=3):
                                analysis_fresh = True
                    except Exception:
                        pass
                
                # If we have an upcoming catalyst and no fresh AI analysis, pre-cache it!
                if has_catalyst and not analysis_fresh:
                    print(f"[{__creator__} Stock Bot] Upcoming catalyst detected for {ticker}! Generating AI analysis...")
                    try:
                        analysis_data = AIBrain.analyze_stock(stock_details)
                        # Save to cache
                        with open(analysis_file, "w") as f:
                            json.dump(analysis_data, f, indent=2)
                        print(f"[{__creator__} Stock Bot] Cached AI analysis for {ticker}.")
                        ai_analyzed_count += 1
                        # Sleep between AI calls to avoid rapid API depletion
                        time.sleep(2.0)
                    except Exception as e:
                        print(f"[{__creator__} Stock Bot] Failed to generate AI analysis for {ticker}: {e}")
                elif has_catalyst and analysis_fresh:
                    print(f"[{__creator__} Stock Bot] Catalyst exists for {ticker}, but fresh AI analysis is already cached.")
                    
        print(f"[{__creator__} Stock Bot] Scan pass finished. Crawled: {crawled_count}, AI Analyzed/Pre-cached: {ai_analyzed_count}")
        
        if not continuous or test_mode:
            break
            
        # Continuous mode: Sleep 30 minutes before scanning everything again
        sleep_minutes = 30
        print(f"[{__creator__} Stock Bot] Sleeping for {sleep_minutes} minutes before next full market scan...")
        time.sleep(sleep_minutes * 60)

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Autonomous Stock Catalyst Crawler and AI pre-cacher.")
    parser.add_argument("--limit", type=int, default=1000, help="Max number of equities to scan (default 1000).")
    parser.add_argument("--test-mode", action="store_true", help="Runs for only 5 stocks to test the system and exit.")
    parser.add_argument("--scan-only", action="store_true", help="Skips AI analysis and pre-caching, only scans/refreshes Yahoo Finance metrics.")
    parser.add_argument("--continuous", action="store_true", help="Runs continuously, scanning periodically.")
    
    args = parser.parse_args()
    run_agent(limit=args.limit, test_mode=args.test_mode, scan_only=args.scan_only, continuous=args.continuous)
