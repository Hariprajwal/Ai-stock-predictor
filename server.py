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

import config
from crawler import (
    load_cached_stock_data, 
    crawl_and_cache_ticker, 
    resolve_ticker, 
    format_indian_currency
)

app = FastAPI(title="Indian Stock Dividend & Earnings Calendar API")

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
        # Load cache, will crawl default watchlists if empty/stale
        load_cached_stock_data()
    except Exception as e:
        print(f"Error initializing cache on startup: {e}")

class SearchRequest(BaseModel):
    ticker: str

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
    Generates a deep AI analysis for a ticker using Cerebras LLM.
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
            if last_upd_str:
                last_upd = datetime.datetime.strptime(last_upd_str, "%Y-%m-%d %H:%M:%S")
                if datetime.datetime.now() - last_upd < datetime.timedelta(days=3):
                    print(f"Returning cached AI analysis for {resolved}...")
                    return cached_analysis
        except Exception as e:
            print(f"Error loading analysis cache: {e}")
            
    # Call Cerebras API
    print(f"Generating AI analysis for {resolved} via Cerebras...")
    
    system_prompt = """You are an elite Indian stock market research analyst and financial advisor.
Your task is to analyze the provided Indian stock data and news, and write a premium, detailed, and objective investment analysis report in clean Markdown format.
You must focus heavily on the Indian context (NSE/BSE, INR currency, Indian economic climate, RBI policies, domestic consumption, and tax rules like DDT/capital gains if relevant).
Use the currency symbol ₹ for all monetary values. Formats large numbers in Lakhs or Crores where appropriate (e.g. ₹5,000 Cr).
Write the report in a professional, engaging, and structured format. Avoid generic statements; be specific to the stock's actual sector and metrics.
Do not mention the prompt. Focus on generating a high-quality report.
"""

    # Format stock stats for the prompt
    currency = stock_details.get("currency", "INR")
    formatted_pe = stock_details.get("pe_ratio")
    pe_str = f"{formatted_pe:.1f}" if formatted_pe else "N/A"
    
    news_titles = [item.get("title") for item in stock_details.get("news", [])]
    news_context = "\n".join([f"- {t}" for t in news_titles]) if news_titles else "No recent news."
    
    div_history_str = ""
    for d in stock_details.get("dividends_history", [])[:5]:
        div_history_str += f"- {d['date']}: ₹{d['amount']:.2f}\n"
        
    user_prompt = f"""Generate an investment analysis report for:
Stock Ticker: {resolved}
Company Name: {stock_details.get("name")}
Sector/Industry: {stock_details.get("sector")} / {stock_details.get("industry")}
Current Price: {stock_details.get("formatted_price")} ({currency})
Dividend Yield: {stock_details.get("dividend_yield", 0):.2f}%
Payout Ratio: {stock_details.get("payout_ratio", 0):.2f}%
Market Capitalization: {stock_details.get("formatted_market_cap")}
P/E Ratio: {pe_str}
52-Week Range: {stock_details.get("formatted_fifty_two_low")} - {stock_details.get("formatted_fifty_two_high")}

Recent Dividends:
{div_history_str if div_history_str else "No recent dividends."}

Recent Headlines:
{news_context}

In your analysis, please structure the Markdown output with:
1. **Overview & Business Health**: Analyze their core business, competitive advantage (moat) in India, and financial health.
2. **Upcoming Catalysts (Earnings & Dividends)**: Detail what investors should look for in their upcoming earnings reports or dividend payments. Is the dividend safe and sustainable?
3. **Sentiment Analysis**: Provide an overall sentiment (Bullish, Bearish, or Neutral) and explain why, factoring in current Indian market trends.
4. **Key Risks & Headwinds**: Highlight 2-3 significant risks facing the company in the Indian market (e.g., regulatory hurdles, competition, inflation).
5. **Pros & Cons (Bullet list)**: High-level positive and negative summary.
6. **Verdict & Score**: Give a rating score out of 10 and a brief summary opinion.
"""

    headers = {
        "Authorization": f"Bearer {config.CEREBRAS_API_KEY}",
        "Content-Type": "application/json",
        "User-Agent": "Mozilla/5.0"
    }

    payload = {
        "model": config.CEREBRAS_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt}
        ],
        "temperature": 0.2,
        "max_tokens": 1500
    }

    try:
        response = requests.post(config.CEREBRAS_API_URL, headers=headers, json=payload, timeout=30)
        response.raise_for_status()
        res_json = response.json()
        
        analysis_content = res_json["choices"][0]["message"]["content"]
        
        # Structure the output response
        analysis_data = {
            "ticker": resolved,
            "name": stock_details.get("name"),
            "analysis_md": analysis_content,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
        
        # Save to cache
        with open(analysis_cache_file, "w") as f:
            json.dump(analysis_data, f, indent=2)
            
        return analysis_data
        
    except Exception as e:
        print(f"Cerebras API call failed for {resolved}: {e}")
        # Generate a fallback text if Cerebras fails so the app continues to function
        fallback_md = f"""### AI Analysis Fallback
We were unable to reach the Cerebras AI API for {stock_details.get("name")} ({resolved}). 
However, here is an automated rule-based analysis:

*   **Financial Health**: The stock is currently trading at {stock_details.get("formatted_price")} with a dividend yield of {stock_details.get("dividend_yield", 0):.2f}%.
*   **Dividend Profile**: The payout ratio is {stock_details.get("payout_ratio", 0):.2f}%. A payout ratio below 60% is generally considered very safe and sustainable for Indian blue-chips.
*   **Market Cap Category**: With a market cap of {stock_details.get("formatted_market_cap")}, this is a major company in the {stock_details.get("sector")} sector.
*   **Investment View**: Please check recent news headlines for regulatory, operational, or macro changes affecting this stock in India.
"""
        return {
            "ticker": resolved,
            "name": stock_details.get("name"),
            "analysis_md": fallback_md,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "is_fallback": True
        }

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
        return {"message": "Welcome to the Indian Stock Calendar API! Build/dist folder not found yet."}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("server:app", host="0.0.0.0", port=config.PORT, reload=True)
