import os
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

CEREBRAS_API_KEY = os.getenv("CEREBRAS_API_KEY", "csk-vtktpre2hyt5mvfve4e95vfdfeny294d4mf2wpm48f2wny9f")
CEREBRAS_MODEL = os.getenv("CEREBRAS_MODEL", "gpt-oss-120b")
CEREBRAS_API_URL = "https://api.cerebras.ai/v1/chat/completions"

PORT = int(os.getenv("PORT", 8000))

# Cache configuration
CACHE_DIR = os.path.join(os.path.dirname(__file__), "data_cache")
os.makedirs(CACHE_DIR, exist_ok=True)
os.makedirs(os.path.join(CACHE_DIR, "analysis"), exist_ok=True)

# Curated List of Top Indian Tickers (NSE)
# Focused heavily on high-dividend and major companies in the news
DEFAULT_INDIAN_TICKERS = [
    "RELIANCE.NS",   # Reliance Industries (Energy/Retail/Telecom)
    "TCS.NS",        # Tata Consultancy Services (IT)
    "INFY.NS",       # Infosys (IT)
    "HDFCBANK.NS",   # HDFC Bank (Banking)
    "ICICIBANK.NS",  # ICICI Bank (Banking)
    "SBIN.NS",       # State Bank of India (Banking)
    "ITC.NS",        # ITC Limited (Conglomerate/Tobacco/High dividend)
    "COALINDIA.NS",  # Coal India (Mining/Government/High dividend yield)
    "HINDUNILVR.NS", # Hindustan Unilever (FMCG)
    "LT.NS",         # Larsen & Toubro (Infrastructure)
    "BHARTIARTL.NS", # Bharti Airtel (Telecom)
    "TATAMOTORS.NS", # Tata Motors (Automotive/EV)
    "TATASTEEL.NS",  # Tata Steel (Metals)
    "NTPC.NS",       # NTPC Limited (Power/High dividend)
    "RECLTD.NS",     # REC Limited (Finance/High dividend)
    "PFC.NS",        # Power Finance Corporation (Finance/High dividend)
    "IOC.NS",        # Indian Oil Corporation (Energy/High dividend)
    "ONGC.NS",       # Oil & Natural Gas Corp (Energy/High dividend)
    "POWERGRID.NS",  # Power Grid Corp of India (Power/High dividend)
    "ASIANPAINT.NS", # Asian Paints (Paints)
    "M&M.NS",        # Mahindra & Mahindra (Automotive)
    "SUNPHARMA.NS"   # Sun Pharmaceutical (Pharma)
]
