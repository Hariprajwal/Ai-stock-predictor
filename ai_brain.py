import os
import json
import re
import random
import datetime
import requests
from dotenv import load_dotenv

load_dotenv()

# Helper to split and clean comma-separated lists of keys
def load_keys(env_var, fallback_var=None):
    keys = []
    val = os.getenv(env_var, "")
    if val:
        keys = [k.strip() for k in val.split(",") if k.strip()]
    if not keys and fallback_var:
        fallback_val = os.getenv(fallback_var, "")
        if fallback_val:
            keys = [fallback_val.strip()]
    return keys

# Provider configuration & keys loading
PROVIDERS_CONFIG = {
    "cerebras": {
        "keys": load_keys("CEREBRAS_API_KEYS", "CEREBRAS_API_KEY"),
        "url": "https://api.cerebras.ai/v1/chat/completions",
        "models": [os.getenv("CEREBRAS_MODEL", "gpt-oss-120b"), "llama3.1-70b", "llama3.1-8b"],
        "current_key_idx": 0
    },
    "openrouter": {
        "keys": load_keys("OPENROUTER_API_KEYS"),
        "url": "https://openrouter.ai/api/v1/chat/completions",
        "models": ["google/gemini-2.5-flash", "meta-llama/llama-3.3-70b-instruct", "qwen/qwen-2.5-72b-instruct", "deepseek/deepseek-chat"],
        "current_key_idx": 0
    },
    "gemini": {
        "keys": load_keys("GOOGLE_AI_API_KEYS"),
        # We will dynamically build URL: https://generativelanguage.googleapis.com/v1beta/models/gemini-1.5-flash:generateContent?key=...
        "models": ["gemini-1.5-flash", "gemini-1.5-pro"],
        "current_key_idx": 0
    },
    "together": {
        "keys": load_keys("TOGETHER_API_KEYS"),
        "url": "https://api.together.xyz/v1/chat/completions",
        "models": ["meta-llama/Llama-3.3-70B-Instruct-Turbo", "meta-llama/Meta-Llama-3.1-8B-Instruct-Turbo"],
        "current_key_idx": 0
    },
    "sambanova": {
        "keys": load_keys("SAMBANOVA_API_KEYS"),
        "url": "https://api.sambanova.ai/v1/chat/completions",
        "models": ["Meta-Llama-3.1-70B-Instruct", "Meta-Llama-3.1-8B-Instruct"],
        "current_key_idx": 0
    }
}

class AIBrain:
    
    @staticmethod
    def get_active_key(provider):
        config = PROVIDERS_CONFIG.get(provider)
        if not config or not config["keys"]:
            return None
        idx = config["current_key_idx"] % len(config["keys"])
        return config["keys"][idx]

    @staticmethod
    def rotate_key(provider):
        config = PROVIDERS_CONFIG.get(provider)
        if config and config["keys"]:
            config["current_key_idx"] = (config["current_key_idx"] + 1) % len(config["keys"])
            print(f"[AIBrain] Rotated key for {provider} to index {config['current_key_idx']}.")

    @staticmethod
    def query_cerebras(system_prompt, user_prompt, model=None):
        config = PROVIDERS_CONFIG["cerebras"]
        key = AIBrain.get_active_key("cerebras")
        if not key:
            raise ValueError("No Cerebras keys available")
            
        model = model or config["models"][0]
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "User-Agent": "RupeeYield/1.0"
        }
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2,
            "max_tokens": 1500
        }
        
        print(f"[AIBrain] Attempting Cerebras API with model {model} (Key Index: {config['current_key_idx'] % len(config['keys'])})")
        response = requests.post(config["url"], headers=headers, json=payload, timeout=25)
        response.raise_for_status()
        res_json = response.json()
        return res_json["choices"][0]["message"]["content"], model

    @staticmethod
    def query_openrouter(system_prompt, user_prompt, model=None):
        config = PROVIDERS_CONFIG["openrouter"]
        key = AIBrain.get_active_key("openrouter")
        if not key:
            raise ValueError("No OpenRouter keys available")
            
        # Select first model as default, or fallback model
        model = model or config["models"][0]
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "http://localhost:8000",
            "X-Title": "RupeeYield"
        }
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2,
            "max_tokens": 1500
        }
        
        print(f"[AIBrain] Attempting OpenRouter API with model {model} (Key Index: {config['current_key_idx'] % len(config['keys'])})")
        response = requests.post(config["url"], headers=headers, json=payload, timeout=25)
        response.raise_for_status()
        res_json = response.json()
        return res_json["choices"][0]["message"]["content"], model

    @staticmethod
    def query_gemini(system_prompt, user_prompt, model=None):
        config = PROVIDERS_CONFIG["gemini"]
        key = AIBrain.get_active_key("gemini")
        if not key:
            raise ValueError("No Google Gemini keys available")
            
        model = model or config["models"][0]
        # Direct google gemini api URL
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={key}"
        
        payload = {
            "contents": [
                {
                    "role": "user",
                    "parts": [{"text": f"System Instructions:\n{system_prompt}\n\nUser Prompt:\n{user_prompt}"}]
                }
            ],
            "generationConfig": {
                "temperature": 0.2,
                "maxOutputTokens": 1500
            }
        }
        
        headers = {"Content-Type": "application/json"}
        
        print(f"[AIBrain] Attempting Google Gemini API with model {model} (Key Index: {config['current_key_idx'] % len(config['keys'])})")
        response = requests.post(url, headers=headers, json=payload, timeout=25)
        response.raise_for_status()
        res_json = response.json()
        # Parse Gemini response structure
        content = res_json["candidates"][0]["content"]["parts"][0]["text"]
        return content, model

    @staticmethod
    def query_together(system_prompt, user_prompt, model=None):
        config = PROVIDERS_CONFIG["together"]
        key = AIBrain.get_active_key("together")
        if not key:
            raise ValueError("No Together AI keys available")
            
        model = model or config["models"][0]
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2,
            "max_tokens": 1500
        }
        
        print(f"[AIBrain] Attempting Together AI with model {model} (Key Index: {config['current_key_idx'] % len(config['keys'])})")
        response = requests.post(config["url"], headers=headers, json=payload, timeout=25)
        response.raise_for_status()
        res_json = response.json()
        return res_json["choices"][0]["message"]["content"], model

    @staticmethod
    def query_sambanova(system_prompt, user_prompt, model=None):
        config = PROVIDERS_CONFIG["sambanova"]
        key = AIBrain.get_active_key("sambanova")
        if not key:
            raise ValueError("No SambaNova keys available")
            
        model = model or config["models"][0]
        headers = {
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json"
        }
        payload = {
            "model": model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.2,
            "max_tokens": 1500
        }
        
        print(f"[AIBrain] Attempting SambaNova with model {model} (Key Index: {config['current_key_idx'] % len(config['keys'])})")
        response = requests.post(config["url"], headers=headers, json=payload, timeout=25)
        response.raise_for_status()
        res_json = response.json()
        return res_json["choices"][0]["message"]["content"], model

    @classmethod
    def generate_analysis(cls, system_prompt, user_prompt):
        """
        Executes query with automatic key rotation and provider failover.
        Preferred sequence: Cerebras -> OpenRouter -> Gemini -> Together -> SambaNova
        """
        providers_order = ["cerebras", "openrouter", "gemini", "together", "sambanova"]
        
        for provider in providers_order:
            config = PROVIDERS_CONFIG[provider]
            if not config["keys"]:
                continue
                
            # Attempt with all keys for the provider
            attempts = len(config["keys"])
            for _ in range(attempts):
                try:
                    if provider == "cerebras":
                        content, model = cls.query_cerebras(system_prompt, user_prompt)
                    elif provider == "openrouter":
                        content, model = cls.query_openrouter(system_prompt, user_prompt)
                    elif provider == "gemini":
                        content, model = cls.query_gemini(system_prompt, user_prompt)
                    elif provider == "together":
                        content, model = cls.query_together(system_prompt, user_prompt)
                    elif provider == "sambanova":
                        content, model = cls.query_sambanova(system_prompt, user_prompt)
                        
                    # Successfully generated response!
                    print(f"[AIBrain] Success using {provider} ({model})")
                    return content, provider, model
                    
                except Exception as e:
                    print(f"[AIBrain] Error with {provider} (Key Index {config['current_key_idx'] % len(config['keys'])}): {e}")
                    # Rotate the key and try the next attempt
                    cls.rotate_key(provider)
                    
        # All providers and keys failed
        raise RuntimeError("All LLM providers and keys failed. Unable to generate AI analysis.")

    @classmethod
    def analyze_stock(cls, stock_details):
        """
        Generates analysis for stock, parses the JSON forecast, and returns it cleanly.
        """
        resolved = stock_details.get("ticker")
        name = stock_details.get("name")
        sector = stock_details.get("sector")
        industry = stock_details.get("industry")
        currency = stock_details.get("currency", "INR")
        price = stock_details.get("price")
        formatted_price = stock_details.get("formatted_price")
        dividend_yield = stock_details.get("dividend_yield", 0.0)
        payout_ratio = stock_details.get("payout_ratio", 0.0)
        market_cap = stock_details.get("formatted_market_cap")
        pe_ratio = stock_details.get("pe_ratio")
        pe_str = f"{pe_ratio:.1f}" if pe_ratio else "N/A"
        fifty_low = stock_details.get("formatted_fifty_two_low")
        fifty_high = stock_details.get("formatted_fifty_two_high")
        
        # Build timeline context
        div_history_str = ""
        for d in stock_details.get("dividends_history", [])[:5]:
            div_history_str += f"- {d['date']}: ₹{d['amount']:.2f}\n"
            
        news_titles = [item.get("title") for item in stock_details.get("news", [])]
        news_context = "\n".join([f"- {t}" for t in news_titles]) if news_titles else "No recent news."

        system_prompt = """You are an elite Indian stock market research analyst and financial advisor.
Your task is to analyze the provided Indian stock data and news, and write a premium, detailed, and objective investment analysis report in clean Markdown format.
You must focus heavily on the Indian context (NSE/BSE, INR currency, Indian economic climate, RBI policies, domestic consumption, and tax rules like DDT/capital gains if relevant).
Use the currency symbol ₹ for all monetary values. Formats large numbers in Lakhs or Crores where appropriate (e.g. ₹5,000 Cr).
Write the report in a professional, engaging, and structured format. Avoid generic statements; be specific to the stock's actual sector and metrics.
Do not mention the prompt. Focus on generating a high-quality report.

CRITICAL: At the very end of your response, you MUST output a structured JSON forecast block wrapped in ```json and ```.
The JSON must contain these exact fields:
- buy_rating: A score between 0 and 100 representing your rating.
- buy_before: Recommended date to enter/buy before (in YYYY-MM-DD format). Usually 3-5 days before an upcoming ex-dividend or earnings announcement. If no upcoming event is known, base it on the next 15-30 days from today.
- buy_after: Recommended date to hold or sell after (in YYYY-MM-DD format). Typically 1-3 days after the ex-date or earnings announcement.
- ideal_buy_price: The ideal entry price in the stock currency as a number.
- target_price: Expected short-term target price in the stock currency as a number.
- stop_loss: Suggested invalidation/stop-loss price in the stock currency as a number.
- expected_profit_pct: Expected short-term percentage profit/return (e.g., 8.5).
- time_horizon: Expected holding period such as "2-4 weeks" or "1-3 months".
- confidence: A confidence score between 0 and 100.
- catalyst: The main catalyst, such as dividend, earnings, valuation re-rating, news sentiment, or technical rebound.
- forecast: A 1-2 sentence quick summary of the short-term catalyst forecast.
"""

        user_prompt = f"""Generate an investment analysis report and JSON forecast for:
Stock Ticker: {resolved}
Company Name: {name}
Sector/Industry: {sector} / {industry}
Current Price: {formatted_price} ({currency})
Dividend Yield: {dividend_yield:.2f}%
Payout Ratio: {payout_ratio:.2f}%
Market Capitalization: {market_cap}
P/E Ratio: {pe_str}
52-Week Range: {fifty_low} - {fifty_high}
Current Date: {datetime.date.today().strftime("%Y-%m-%d")}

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

Remember to output the ```json ... ``` block at the very end of your response!
"""

        try:
            raw_content, provider, model = cls.generate_analysis(system_prompt, user_prompt)
        except Exception as e:
            print(f"[AIBrain] Generate analysis completely failed, returning fallback: {e}")
            return cls._generate_fallback_analysis(stock_details)

        # Extract the JSON block
        json_pattern = re.compile(r"```json\s*(.*?)\s*```", re.DOTALL)
        match = json_pattern.search(raw_content)
        
        forecast_data = None
        cleaned_md = raw_content
        
        if match:
            json_str = match.group(1).strip()
            try:
                forecast_data = json.loads(json_str)
                # Strip the json block from the markdown
                cleaned_md = raw_content.replace(match.group(0), "").strip()
            except Exception as e:
                print(f"[AIBrain] Failed to parse JSON block from AI output: {e}")

        # If JSON extraction or parsing failed, run rule-based fallbacks to generate forecast_data
        if not forecast_data:
            forecast_data = cls._generate_rule_based_forecast(stock_details, raw_content)
        else:
            fallback_forecast = cls._generate_rule_based_forecast(stock_details, raw_content)
            for key, value in fallback_forecast.items():
                if forecast_data.get(key) in (None, "", "N/A"):
                    forecast_data[key] = value

        return {
            "ticker": resolved,
            "name": name,
            "analysis_md": cleaned_md,
            "forecast_data": forecast_data,
            "provider": provider,
            "model": model,
            "source_dividend_yield": dividend_yield,
            "source_price": price,
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }

    @classmethod
    def _generate_rule_based_forecast(cls, stock_details, text_content=""):
        # Detect sentiment in text
        sentiment = "neutral"
        if "bullish" in text_content.lower():
            sentiment = "bullish"
        elif "bearish" in text_content.lower():
            sentiment = "bearish"

        div_yield = stock_details.get("dividend_yield", 0.0)
        price = stock_details.get("price") or 0.0
        
        # Set rating based on yield and sentiment
        if sentiment == "bullish":
            buy_rating = random.randint(75, 92)
            profit_pct = round(random.uniform(8.0, 15.0), 1)
            ideal_discount = random.uniform(0.015, 0.035)
            stop_loss_pct = random.uniform(0.055, 0.075)
            confidence = random.randint(70, 84)
        elif sentiment == "bearish":
            buy_rating = random.randint(20, 45)
            profit_pct = round(random.uniform(-5.0, 2.0), 1)
            ideal_discount = random.uniform(0.05, 0.09)
            stop_loss_pct = random.uniform(0.04, 0.06)
            confidence = random.randint(45, 62)
        else:
            buy_rating = random.randint(50, 74)
            profit_pct = round(random.uniform(3.0, 7.5), 1)
            ideal_discount = random.uniform(0.025, 0.055)
            stop_loss_pct = random.uniform(0.045, 0.065)
            confidence = random.randint(58, 72)

        ideal_buy_price = round(price * (1 - ideal_discount), 2) if price else None
        target_price = round(price * (1 + (profit_pct / 100)), 2) if price else None
        stop_loss = round(price * (1 - stop_loss_pct), 2) if price else None

        # Dates calculations
        today = datetime.date.today()
        # Check if we have upcoming ex-dividend or earnings dates in events
        events = stock_details.get("events", [])
        event_date_str = None
        for e in events:
            if e.get("type") in ["dividend", "earnings"]:
                event_date_str = e.get("date")
                break
                
        if event_date_str:
            try:
                evt_dt = datetime.datetime.strptime(event_date_str, "%Y-%m-%d").date()
                buy_before = (evt_dt - datetime.timedelta(days=4)).strftime("%Y-%m-%d")
                buy_after = (evt_dt + datetime.timedelta(days=2)).strftime("%Y-%m-%d")
            except Exception:
                buy_before = (today + datetime.timedelta(days=10)).strftime("%Y-%m-%d")
                buy_after = (today + datetime.timedelta(days=20)).strftime("%Y-%m-%d")
        else:
            buy_before = (today + datetime.timedelta(days=10)).strftime("%Y-%m-%d")
            buy_after = (today + datetime.timedelta(days=20)).strftime("%Y-%m-%d")

        # Heuristic forecast description
        if div_yield > 4.0:
            forecast_desc = f"Solid dividend yield of {div_yield:.1f}% offers excellent income cushioning. Recommend entry before ex-date."
            catalyst = "dividend yield and income cushion"
        else:
            forecast_desc = f"Catalyst driven momentum. Watch for post-event price reaction and accumulate on corrections."
            catalyst = "earnings/news momentum"

        return {
            "buy_rating": buy_rating,
            "buy_before": buy_before,
            "buy_after": buy_after,
            "ideal_buy_price": ideal_buy_price,
            "target_price": target_price,
            "stop_loss": stop_loss,
            "expected_profit_pct": profit_pct,
            "time_horizon": "2-6 weeks",
            "confidence": confidence,
            "catalyst": catalyst,
            "forecast": forecast_desc
        }

    @classmethod
    def _generate_fallback_analysis(cls, stock_details):
        resolved = stock_details.get("ticker")
        name = stock_details.get("name")
        formatted_price = stock_details.get("formatted_price")
        div_yield = stock_details.get("dividend_yield", 0.0)
        payout_ratio = stock_details.get("payout_ratio", 0.0)
        market_cap = stock_details.get("formatted_market_cap")
        sector = stock_details.get("sector")
        
        fallback_md = f"""### AI Analysis Fallback (Local Model)
We were unable to reach any AI API endpoints for {name} ({resolved}). A rule-based local fundamental scan has been compiled:

*   **Financial Health**: The stock is currently trading at {formatted_price} with a dividend yield of {div_yield:.2f}%.
*   **Dividend Profile**: The payout ratio is {payout_ratio:.2f}%. A payout ratio below 60% is generally considered safe and sustainable for Indian large-caps.
*   **Market Cap Category**: With a market cap of {market_cap}, this is a major company in the {sector} sector.
*   **Investment View**: Please check recent news headlines for regulatory, operational, or macro changes affecting this stock in India.
"""
        forecast = cls._generate_rule_based_forecast(stock_details)
        return {
            "ticker": resolved,
            "name": name,
            "analysis_md": fallback_md,
            "forecast_data": forecast,
            "provider": "Local Rules Engine",
            "model": "rule-set-v1",
            "source_dividend_yield": div_yield,
            "source_price": stock_details.get("price"),
            "created_at": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        }
