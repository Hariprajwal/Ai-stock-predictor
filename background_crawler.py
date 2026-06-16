import os
import threading
import time

from crawler import crawl_and_cache_ticker, get_nse_equity_universe
from market_db import (
    get_crawl_status,
    get_next_crawl_ticker,
    init_market_db,
    mark_crawl_attempt,
    mark_crawl_result,
    upsert_universe,
)

_worker_thread = None
_stop_event = threading.Event()


def background_crawl_enabled():
    return os.getenv("BACKGROUND_CRAWLER_ENABLED", "1").strip().lower() not in {"0", "false", "no"}


def crawl_delay_seconds():
    try:
        return max(10, int(os.getenv("BACKGROUND_CRAWLER_DELAY_SECONDS", "45")))
    except ValueError:
        return 45


def _crawl_loop():
    init_market_db()
    universe = get_nse_equity_universe()
    upsert_universe(universe)
    print(f"[BackgroundCrawler] Loaded {len(universe)} NSE stocks into crawl queue.")

    while not _stop_event.is_set():
        ticker = get_next_crawl_ticker()
        if not ticker:
            time.sleep(60)
            continue

        print(f"[BackgroundCrawler] Crawling {ticker}...")
        mark_crawl_attempt(ticker)
        try:
            stock = crawl_and_cache_ticker(ticker)
            if stock:
                mark_crawl_result(ticker, success=True)
                print(f"[BackgroundCrawler] Finished {ticker}.")
            else:
                mark_crawl_result(ticker, success=False, error="No stock data returned")
                print(f"[BackgroundCrawler] No data returned for {ticker}.")
        except Exception as exc:
            mark_crawl_result(ticker, success=False, error=exc)
            print(f"[BackgroundCrawler] Error crawling {ticker}: {exc}")

        _stop_event.wait(crawl_delay_seconds())


def start_background_crawler():
    global _worker_thread
    if not background_crawl_enabled():
        print("[BackgroundCrawler] Disabled by BACKGROUND_CRAWLER_ENABLED.")
        return
    if _worker_thread and _worker_thread.is_alive():
        return
    _stop_event.clear()
    _worker_thread = threading.Thread(target=_crawl_loop, name="rupeeyield-background-crawler", daemon=True)
    _worker_thread.start()


def stop_background_crawler():
    _stop_event.set()


def crawler_runtime_status():
    status = get_crawl_status()
    status["enabled"] = background_crawl_enabled()
    status["delay_seconds"] = crawl_delay_seconds()
    status["worker_alive"] = bool(_worker_thread and _worker_thread.is_alive())
    return status
