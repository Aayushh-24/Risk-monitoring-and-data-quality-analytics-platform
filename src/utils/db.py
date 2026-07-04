"""
db.py
-----
Thin SQLAlchemy wrapper so every module talks to "the database" through one
interface, whether that database is the bundled SQLite file (zero-config
demo / Streamlit Cloud) or a real PostgreSQL instance (production).

Usage:
    from src.utils.db import get_engine, read_sql, write_df

    engine = get_engine()
    df = read_sql("SELECT * FROM transactions LIMIT 10")
    write_df(df, "transactions", if_exists="replace")
"""
from __future__ import annotations

import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.engine import Engine

from src import config

_ENGINE: Engine | None = None


def get_engine() -> Engine:
    """Return a (cached) SQLAlchemy engine pointed at DATABASE_URL."""
    global _ENGINE
    if _ENGINE is None:
        connect_args = {}
        if config.DATABASE_URL.startswith("sqlite"):
            connect_args = {"check_same_thread": False}
        _ENGINE = create_engine(config.DATABASE_URL, connect_args=connect_args)
    return _ENGINE


def execute(sql: str, params: dict | None = None) -> None:
    """Run a DDL/DML statement (CREATE TABLE, INSERT, etc.)."""
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text(sql), params or {})


def execute_script(sql_script: str) -> None:
    """Run a multi-statement SQL script (split on ';')."""
    engine = get_engine()
    statements = [s.strip() for s in sql_script.split(";") if s.strip()]
    with engine.begin() as conn:
        for stmt in statements:
            try:
                conn.execute(text(stmt))
            except Exception as exc:  # pragma: no cover
                # Postgres-only syntax (e.g. SERIAL) is tolerated when running
                # against SQLite by falling back gracefully; real failures
                # still surface to the caller.
                if "syntax error" not in str(exc).lower():
                    raise


def read_sql(sql: str, params: dict | None = None) -> pd.DataFrame:
    engine = get_engine()
    return pd.read_sql(text(sql), engine, params=params or {})


def write_df(df: pd.DataFrame, table_name: str, if_exists: str = "replace", index: bool = False) -> None:
    engine = get_engine()
    df.to_sql(table_name, engine, if_exists=if_exists, index=index, chunksize=5000)


def table_exists(table_name: str) -> bool:
    engine = get_engine()
    try:
        with engine.connect() as conn:
            conn.execute(text(f"SELECT 1 FROM {table_name} LIMIT 1"))
        return True
    except Exception:
        return False
