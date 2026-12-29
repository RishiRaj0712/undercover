"""The SQLite database and the data it starts from."""

import json
import os
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Annotated, Any

from fastapi import Depends, HTTPException

BACKEND = Path(__file__).parent
DATA = BACKEND.parent / "data"

SCHEMA = """
DROP TABLE IF EXISTS payments;
DROP TABLE IF EXISTS sign_offs;
DROP TABLE IF EXISTS decisions;
DROP TABLE IF EXISTS steps;
DROP TABLE IF EXISTS claims;
DROP TABLE IF EXISTS policies;
DROP TABLE IF EXISTS customers;
DROP TABLE IF EXISTS handlers;
DROP TABLE IF EXISTS company;

CREATE TABLE company (name TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE policies (policy_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE customers (customer_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE handlers (handler_id TEXT PRIMARY KEY, record TEXT NOT NULL);
CREATE TABLE claims (
    claim_id TEXT PRIMARY KEY,
    position INTEGER NOT NULL,
    record TEXT NOT NULL,
    thread_id TEXT,
    started_at TEXT
);
CREATE TABLE steps (
    step_id INTEGER PRIMARY KEY AUTOINCREMENT,
    claim_id TEXT NOT NULL REFERENCES claims,
    thread_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    name TEXT NOT NULL,
    content TEXT NOT NULL,
    recorded_at TEXT NOT NULL
);
CREATE TABLE decisions (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    decision TEXT NOT NULL,
    payout REAL NOT NULL,
    reason TEXT NOT NULL,
    policy_section TEXT NOT NULL,
    decided_at TEXT NOT NULL
);
CREATE TABLE sign_offs (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    handler_id TEXT NOT NULL REFERENCES handlers,
    signed_off_at TEXT NOT NULL
);
CREATE TABLE payments (
    claim_id TEXT PRIMARY KEY REFERENCES claims,
    amount REAL NOT NULL,
    paid_at TEXT NOT NULL
);
"""


def database_path() -> Path:
    """Return the database file, which DATABASE_PATH can change."""
    return Path(os.getenv("DATABASE_PATH") or BACKEND / "undercover.db")


def connect() -> sqlite3.Connection:
    """Open the database."""
    db = sqlite3.connect(database_path(), check_same_thread=False)
    db.row_factory = sqlite3.Row
    db.execute("PRAGMA foreign_keys = ON")
    return db


def load(name: str) -> Any:
    """Read one of the files in data/."""
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def seed() -> None:
    """Rebuild the database from data/, with every claim waiting."""
    db = connect()
    db.executescript(SCHEMA)
    company = load("company.json")
    with db:
        db.execute(
            "INSERT INTO company VALUES (?, ?)", (company["name"], json.dumps(company))
        )
        db.executemany(
            "INSERT INTO policies VALUES (?, ?)",
            [(p["policy_id"], json.dumps(p)) for p in load("policies.json")],
        )
        db.executemany(
            "INSERT INTO customers VALUES (?, ?)",
            [(c["customer_id"], json.dumps(c)) for c in load("customers.json")],
        )
        db.executemany(
            "INSERT INTO handlers VALUES (?, ?)",
            [(h["handler_id"], json.dumps(h)) for h in load("handlers.json")],
        )
        db.executemany(
            "INSERT INTO claims (claim_id, position, record) VALUES (?, ?, ?)",
            [
                (c["claim_id"], position, json.dumps(c))
                for position, c in enumerate(load("claims.json"))
            ],
        )
    db.close()


def transaction() -> Iterator[sqlite3.Connection]:
    """Give a request its own connection, committed if the request succeeds."""
    db = connect()
    try:
        with db:
            yield db
    finally:
        db.close()


# "function" scope commits before the response is sent, so the next request sees it.
Database = Annotated[sqlite3.Connection, Depends(transaction, scope="function")]


def fetch_one(db: sqlite3.Connection, sql: str, key: str) -> sqlite3.Row:
    """Return the row for an id, or a 404 if there is none."""
    row = db.execute(sql, (key,)).fetchone()
    if row is None:
        raise HTTPException(404, f"{key} was not found.")
    return row
