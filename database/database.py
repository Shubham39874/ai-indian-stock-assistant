import sqlite3
import os
from datetime import datetime
from typing import List, Dict, Any, Optional

DB_PATH = os.path.join(os.path.dirname(__file__), "recommendations.db")

def get_connection():
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    conn = get_connection()
    cur = conn.cursor()

    # Table 1: Recommendation History (Consistency & Memory)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS recommendations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            date TEXT NOT NULL,
            stock TEXT NOT NULL,
            symbol TEXT NOT NULL,
            price_when_recommended REAL,
            entry_zone TEXT,
            stop_loss REAL,
            target1 REAL,
            target2 REAL,
            score REAL,
            reason TEXT,
            status TEXT DEFAULT 'ACTIVE'
        )
    """)

    # Table 2: User Portfolio
    cur.execute("""
        CREATE TABLE IF NOT EXISTS portfolio (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT UNIQUE NOT NULL,
            stock_name TEXT NOT NULL,
            quantity REAL NOT NULL,
            avg_price REAL NOT NULL,
            sector TEXT DEFAULT 'Unknown',
            added_at TEXT NOT NULL
        )
    """)

    # Table 3: News Audit Log
    cur.execute("""
        CREATE TABLE IF NOT EXISTS news_items (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            symbol TEXT NOT NULL,
            headline TEXT NOT NULL,
            source TEXT,
            published_at TEXT,
            url TEXT,
            classification TEXT,
            saved_at TEXT NOT NULL
        )
    """)

    conn.commit()
    conn.close()

def save_recommendation(rec: Dict[str, Any]):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO recommendations 
        (date, stock, symbol, price_when_recommended, entry_zone, stop_loss, target1, target2, score, reason, status)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        datetime.now().strftime("%Y-%m-%d %H:%M"),
        rec.get("stock"),
        rec.get("symbol"),
        rec.get("price_when_recommended"),
        rec.get("entry_zone"),
        rec.get("stop_loss"),
        rec.get("target1"),
        rec.get("target2"),
        rec.get("score"),
        rec.get("reason"),
        rec.get("status", "ACTIVE")
    ))
    conn.commit()
    conn.close()

def get_recent_recommendations(limit: int = 5) -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM recommendations ORDER BY id DESC LIMIT ?", (limit,))
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

def upsert_portfolio_item(symbol: str, stock_name: str, quantity: float, avg_price: float, sector: str = "Unknown"):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("""
        INSERT INTO portfolio (symbol, stock_name, quantity, avg_price, sector, added_at)
        VALUES (?, ?, ?, ?, ?, ?)
        ON CONFLICT(symbol) DO UPDATE SET
            quantity = excluded.quantity,
            avg_price = excluded.avg_price,
            stock_name = excluded.stock_name,
            sector = excluded.sector,
            added_at = excluded.added_at
    """, (symbol.upper(), stock_name, quantity, avg_price, sector, datetime.now().strftime("%Y-%m-%d")))
    conn.commit()
    conn.close()

def delete_portfolio_item(symbol: str):
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("DELETE FROM portfolio WHERE symbol = ?", (symbol.upper(),))
    conn.commit()
    conn.close()

def get_portfolio_items() -> List[Dict[str, Any]]:
    conn = get_connection()
    cur = conn.cursor()
    cur.execute("SELECT * FROM portfolio ORDER BY symbol ASC")
    rows = [dict(r) for r in cur.fetchall()]
    conn.close()
    return rows

def save_news_batch(symbol: str, items: List[Dict[str, Any]]):
    if not items:
        return
    conn = get_connection()
    cur = conn.cursor()
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    for item in items:
        cur.execute("""
            INSERT INTO news_items (symbol, headline, source, published_at, url, classification, saved_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
        """, (
            symbol,
            item.get("headline"),
            item.get("source"),
            item.get("published_at"),
            item.get("url"),
            item.get("classification"),
            now_str
        ))
    conn.commit()
    conn.close()