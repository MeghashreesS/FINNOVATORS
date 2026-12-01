# Package A  |  owner: Megha
# Database helpers. Every other package calls these and nothing else.
#
#   get_db()  -> sqlite3.Connection      row_factory = sqlite3.Row
#   query(sql, args=(), one=False)       -> list[Row], or Row/None when one=True
#   execute(sql, args=()) -> int         commits, returns lastrowid
#   init_db() -> None                    runs schema.sql then seed.py if the DB is missing

import os
import sqlite3
from flask import current_app, g, has_app_context
import config


def _db_path() -> str:
    if has_app_context():
        return current_app.config.get("DATABASE", config.DATABASE)
    return config.DATABASE


def get_db() -> sqlite3.Connection:
    """Return a cached SQLite connection on Flask's g with Row factory enabled."""
    if has_app_context():
        if "db" not in g:
            conn = sqlite3.connect(_db_path())
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            g.db = conn
        return g.db

    conn = sqlite3.connect(_db_path())
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


def close_db(exception=None) -> None:
    """Close the cached database connection at the end of the request."""
    db_conn = g.pop("db", None)
    if db_conn is not None:
        db_conn.close()


def query(sql: str, args=(), one: bool = False):
    """Execute a parameterised SELECT query and return rows or a single row/None."""
    conn = get_db()
    cur = conn.execute(sql, args)
    rows = cur.fetchall()
    cur.close()
    if not has_app_context():
        conn.close()
    if one:
        return rows[0] if rows else None
    return rows


def execute(sql: str, args=()) -> int:
    """Execute a parameterised INSERT/UPDATE/DELETE, commit, and return lastrowid."""
    conn = get_db()
    cur = conn.execute(sql, args)
    conn.commit()
    last_id = cur.lastrowid
    cur.close()
    if not has_app_context():
        conn.close()
    return last_id


def init_db(app=None) -> None:
    """Create and seed the SQLite database from schema.sql if the file is missing.

    If schema.sql or seed.py fails halfway, the half-built .db file is deleted
    so the next start tries again instead of skipping setup forever.
    """
    if app is not None:
        app.teardown_appcontext(close_db)

    db_path = app.config.get("DATABASE", config.DATABASE) if app is not None else _db_path()
    if os.path.exists(db_path):
        return

    schema_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "schema.sql")
    with open(schema_path, "r", encoding="utf-8") as f:
        schema_sql = f.read()

    try:
        conn = sqlite3.connect(db_path)
        try:
            conn.executescript(schema_sql)
            conn.commit()
        finally:
            conn.close()

        import seed
        if hasattr(seed, "seed_data"):
            if app is not None:
                with app.app_context():
                    seed.seed_data()
            else:
                seed.seed_data()
    except Exception:
        if os.path.exists(db_path):
            os.remove(db_path)
        raise
