"""Database initialization and helpers."""

import json
import os
import sqlite3

DB_PATH = os.getenv("FOLLOWUP_DB", "/tmp/winback.db")


def get_db() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def init_db():
    db = get_db()
    db.executescript("""
        CREATE TABLE IF NOT EXISTS contacts (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            email TEXT UNIQUE NOT NULL,
            name TEXT,
            metadata TEXT DEFAULT '{}',
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS events (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contact_id INTEGER REFERENCES contacts(id),
            trigger_type TEXT NOT NULL,
            payload TEXT DEFAULT '{}',
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE TABLE IF NOT EXISTS sends (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            contact_id INTEGER REFERENCES contacts(id),
            trigger_type TEXT NOT NULL,
            step_index INTEGER,
            scheduled_at TEXT NOT NULL,
            sent_at TEXT,
            status TEXT DEFAULT 'pending',
            channel TEXT DEFAULT 'email',
            content TEXT,
            created_at TEXT DEFAULT (datetime('now'))
        );
        CREATE INDEX IF NOT EXISTS idx_sends_pending ON sends(status, scheduled_at);
    """)
    db.close()


def upsert_contact(db: sqlite3.Connection, email: str, name: str, metadata: dict) -> int:
    row = db.execute("SELECT id FROM contacts WHERE email=?", (email,)).fetchone()
    if row:
        db.execute("UPDATE contacts SET name=?, metadata=? WHERE id=?",
                   (name, json.dumps(metadata), row["id"]))
        db.commit()
        return row["id"]
    cur = db.execute("INSERT INTO contacts (email, name, metadata) VALUES (?,?,?)",
                     (email, name, json.dumps(metadata)))
    db.commit()
    return cur.lastrowid
