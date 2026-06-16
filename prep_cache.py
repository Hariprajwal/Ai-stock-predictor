import os
import json
import datetime
from crawler import crawl_stock_details, CACHE_FILE

print("Prepping cache...")
os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)

# Just crawl a couple to get started
initial_tickers = ["RELIANCE.NS", "TCS.NS", "ITC.NS", "COALINDIA.NS"]
refreshed_data = {
    "stocks": {},
    "last_updated": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
}

for ticker in initial_tickers:
    details = crawl_stock_details(ticker)
    if details:
        refreshed_data["stocks"][ticker] = details

with open(CACHE_FILE, "w") as f:
    json.dump(refreshed_data, f, indent=2)

print("Prepped cache successfully with", len(refreshed_data["stocks"]), "stocks.")
