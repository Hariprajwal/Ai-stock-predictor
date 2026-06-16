import datetime
import json
import os
import sqlite3
from contextlib import contextmanager

from config import CACHE_DIR

DB_FILE = os.path.join(CACHE_DIR, "market_data.sqlite")


def utc_now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


@contextmanager
def db_connection():
    os.makedirs(CACHE_DIR, exist_ok=True)
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def init_market_db():
    with db_connection() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stock_universe (
                ticker TEXT PRIMARY KEY,
                symbol TEXT NOT NULL,
                name TEXT NOT NULL,
                source TEXT NOT NULL,
                last_seen_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS crawl_state (
                ticker TEXT PRIMARY KEY,
                last_attempt_at TEXT,
                last_success_at TEXT,
                status TEXT NOT NULL DEFAULT 'pending',
                error TEXT,
                attempts INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS stock_snapshots (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                ticker TEXT NOT NULL,
                captured_at TEXT NOT NULL,
                trading_date TEXT NOT NULL,
                price REAL,
                dividend_yield REAL,
                payout_ratio REAL,
                market_cap REAL,
                pe_ratio REAL,
                event_count INTEGER NOT NULL DEFAULT 0,
                news_count INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT NOT NULL
            )
            """
        )
        conn.execute("CREATE INDEX IF NOT EXISTS idx_snapshots_ticker_date ON stock_snapshots(ticker, trading_date)")
        conn.execute("CREATE INDEX IF NOT EXISTS idx_crawl_state_success ON crawl_state(last_success_at)")


def upsert_universe(stocks):
    now = utc_now()
    rows = [
        (
            stock["ticker"],
            stock.get("symbol") or stock["ticker"].replace(".NS", ""),
            stock.get("name") or stock["ticker"],
            stock.get("source") or "NSE",
            now,
        )
        for stock in stocks
    ]
    with db_connection() as conn:
        conn.executemany(
            """
            INSERT INTO stock_universe (ticker, symbol, name, source, last_seen_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(ticker) DO UPDATE SET
                symbol=excluded.symbol,
                name=excluded.name,
                source=excluded.source,
                last_seen_at=excluded.last_seen_at
            """,
            rows,
        )
        conn.executemany(
            """
            INSERT OR IGNORE INTO crawl_state (ticker, status)
            VALUES (?, 'pending')
            """,
            [(row[0],) for row in rows],
        )


def mark_crawl_attempt(ticker):
    with db_connection() as conn:
        conn.execute(
            """
            INSERT INTO crawl_state (ticker, last_attempt_at, status, attempts)
            VALUES (?, ?, 'running', 1)
            ON CONFLICT(ticker) DO UPDATE SET
                last_attempt_at=excluded.last_attempt_at,
                status='running',
                attempts=attempts + 1,
                error=NULL
            """,
            (ticker, utc_now()),
        )


def mark_crawl_result(ticker, success, error=None):
    now = utc_now()
    with db_connection() as conn:
        if success:
            conn.execute(
                """
                UPDATE crawl_state
                SET last_success_at=?, status='ok', error=NULL
                WHERE ticker=?
                """,
                (now, ticker),
            )
        else:
            conn.execute(
                """
                UPDATE crawl_state
                SET status='error', error=?
                WHERE ticker=?
                """,
                (str(error)[:500] if error else "crawl failed", ticker),
            )


def record_stock_snapshot(stock):
    if not stock:
        return
    captured_at = utc_now()
    trading_date = datetime.date.today().isoformat()
    with db_connection() as conn:
        conn.execute(
            """
            INSERT INTO stock_snapshots (
                ticker, captured_at, trading_date, price, dividend_yield,
                payout_ratio, market_cap, pe_ratio, event_count, news_count, payload_json
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stock.get("ticker"),
                captured_at,
                trading_date,
                stock.get("price"),
                stock.get("dividend_yield"),
                stock.get("payout_ratio"),
                stock.get("market_cap"),
                stock.get("pe_ratio"),
                len(stock.get("events", [])),
                len(stock.get("news", [])),
                json.dumps(stock),
            ),
        )


def record_cached_stock_snapshots(stocks):
    for stock in stocks.values():
        record_stock_snapshot(stock)


def get_next_crawl_ticker():
    with db_connection() as conn:
        row = conn.execute(
            """
            SELECT u.ticker
            FROM stock_universe u
            LEFT JOIN crawl_state c ON c.ticker = u.ticker
            ORDER BY
                CASE WHEN c.last_success_at IS NULL THEN 0 ELSE 1 END,
                c.last_success_at ASC,
                c.last_attempt_at ASC,
                u.symbol ASC
            LIMIT 1
            """
        ).fetchone()
        return row["ticker"] if row else None


def get_crawl_status():
    with db_connection() as conn:
        counts = conn.execute(
            """
            SELECT
                COUNT(*) AS total,
                SUM(CASE WHEN c.last_success_at IS NOT NULL THEN 1 ELSE 0 END) AS crawled,
                SUM(CASE WHEN c.status = 'running' THEN 1 ELSE 0 END) AS running,
                SUM(CASE WHEN c.status = 'error' THEN 1 ELSE 0 END) AS errors
            FROM stock_universe u
            LEFT JOIN crawl_state c ON c.ticker = u.ticker
            """
        ).fetchone()
        latest = conn.execute(
            """
            SELECT ticker, last_attempt_at, last_success_at, status, error, attempts
            FROM crawl_state
            WHERE last_attempt_at IS NOT NULL
            ORDER BY last_attempt_at DESC
            LIMIT 1
            """
        ).fetchone()
        snapshots = conn.execute("SELECT COUNT(*) AS count FROM stock_snapshots").fetchone()
        return {
            "total": counts["total"] or 0,
            "crawled": counts["crawled"] or 0,
            "running": counts["running"] or 0,
            "errors": counts["errors"] or 0,
            "snapshots": snapshots["count"] or 0,
            "latest": dict(latest) if latest else None,
            "database": DB_FILE,
            "now": utc_now(),
        }


def get_stock_history(ticker, limit=30):
    with db_connection() as conn:
        rows = conn.execute(
            """
            SELECT captured_at, trading_date, price, dividend_yield, payout_ratio,
                   market_cap, pe_ratio, event_count, news_count
            FROM stock_snapshots
            WHERE ticker=?
            ORDER BY captured_at DESC
            LIMIT ?
            """,
            (ticker, limit),
        ).fetchall()
        return [dict(row) for row in rows]
